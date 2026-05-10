import json
import os
import boto3

from urllib.request import Request, urlopen
from urllib.parse import quote
from dataclasses import dataclass, fields
from enum import Enum
from botocore.exceptions import ClientError
import hashlib




# =========================
# ENUMS
# =========================

class MatchResult(Enum):
    VICTORY = 1
    DRAW = 2
    DEFEAT = 3


class MatchType(Enum):
    RANKED = "ranked"
    SOLO_RANKED = "soloRanked"
    TEAM_RANKED = "teamRanked"
    UNKNOWN = "unknown"


MATCH_TYPE_MAP = {m.value: m for m in MatchType}


# =========================
# DATA CLASSES
# =========================

@dataclass
class Stats:
    victories: int = 0
    defeats: int = 0
    draws: int = 0

    ranked_victories: int = 0
    ranked_defeats: int = 0
    ranked_draws: int = 0

    trophies_gained: int = 0
    trophies_lost: int = 0
    star_player_count: int = 0


@dataclass
class Brawler:
    id: str
    name: str
    stats: Stats


@dataclass
class Map:
    mode_id: int
    mode_name: str
    name: str
    stats: Stats


# =========================
# CONFIG (from environment)
# =========================

API_KEY = os.environ["BRAWLSTARS_API_KEY"]
BASE_URL = os.environ["BASE_URL"]
HEADERS = {
    "Authorization": f"Bearer {API_KEY}",
    "User-Agent": "Mozilla/5.0"
}

TABLE_NAME = os.environ["ACTIVE_USERS_TABLE"]
QUEUE_URL  = os.environ["ACTIVE_USERS_QUEUE_URL"]

dynamodb = boto3.resource("dynamodb")
sqs      = boto3.client("sqs")
table    = dynamodb.Table(TABLE_NAME)


# =========================
# HELPERS
# =========================

def get_match_type(battle: dict) -> MatchType:
    return MATCH_TYPE_MAP.get(battle.get("type"), MatchType.UNKNOWN)


def resolve_result(battle: dict) -> MatchResult:
    result = battle.get("result")
    if result:
        return MatchResult[result.upper()]
    return MatchResult.VICTORY if battle.get("trophyChange", 0) > 0 else MatchResult.DEFEAT


def extract_brawler(battle: dict, player_id: str):
    teams = battle.get("teams")
    if teams:
        for team in teams:
            for p in team:
                if p.get("tag") == player_id:
                    b = p.get("brawler", {})
                    return b.get("id"), b.get("name")

    players = battle.get("players")
    if players:
        for p in players:
            if p.get("tag") == player_id:
                b = p.get("brawler", {})
                return b.get("id"), b.get("name")

    return None, None


def is_star_player(battle: dict, player_id: str) -> bool:
    sp = battle.get("starPlayer")
    return sp is not None and sp.get("tag") == player_id

def map_sk(map_name: str) -> str:
    h = hashlib.md5(map_name.encode()).hexdigest()[:12]
    return f"{h}"


# =========================
# STATS HELPERS
# =========================

def update_stats(stats: Stats, result: MatchResult, star: bool,
                 trophy_change: int, ranked: bool):
    if star:
        stats.star_player_count += 1

    if ranked:
        if result == MatchResult.VICTORY:
            stats.ranked_victories += 1
        elif result == MatchResult.DEFEAT:
            stats.ranked_defeats += 1
        else:
            stats.ranked_draws += 1
        return

    if result == MatchResult.VICTORY:
        stats.victories += 1
        stats.trophies_gained += trophy_change
    elif result == MatchResult.DEFEAT:
        stats.defeats += 1
        stats.trophies_lost += -trophy_change
    else:
        stats.draws += 1


def build_increment_expression(stats: Stats) -> tuple[str, dict]:
    """
    Build a DynamoDB UpdateExpression and ExpressionAttributeValues
    that atomically increments every non-zero stat field.
    Zero-value fields are skipped to keep expressions short.
    """
    parts = []
    values = {}
    for f in fields(stats):
        val = stats.__dict__[f.name]
        if val != 0:
            placeholder = f":_{f.name}"
            parts.append(f"{f.name} {placeholder}")
            values[placeholder] = val

    expression = "ADD " + ", ".join(parts) if parts else None
    return expression, values


# =========================
# API CALL
# =========================

def fetch_battles(player_id: str) -> dict:
    url = BASE_URL + quote(player_id) + "/battlelog"
    req = Request(url, headers=HEADERS)
    with urlopen(req) as res:
        return json.load(res)


# =========================
# DYNAMODB — READ LAST BATTLE TIME
# =========================

def get_last_battle_time(userid: str) -> str | None:
    """
    Returns the ISO timestamp of the last processed battle for this user,
    or None if the user has never been seen before.
    """
    try:
        resp = table.get_item(Key={"userid": userid, "SK": "META"})
        item = resp.get("Item")
        return item.get("last_battle_time") if item else None
    except ClientError as e:
        print(f"[ERROR] get_last_battle_time for {userid}: {e}")
        raise


# =========================
# DYNAMODB — WRITE
# =========================

def update_data_in_the_db(userid: str, maps: dict, brawlers: dict, global_stats: Stats, latest_battle_time: str):
    """
    Atomically increments flat stat columns in DynamoDB using ADD expressions.
    No read is needed — ADD initialises missing attributes to 0 automatically,
    so this handles both new and existing items in one call.

    Schema per item:
        PK = userid
        SK = "BRAWLER#<id>" | "MAP#<name>" | "GLOBAL_STATS" | "META"
        Flat stat attributes: victories, defeats, draws, ...  (no nested map)
        Metadata attributes:  brawler_id, brawler_name  /  mode_id, mode_name, map_name
    """

    # --- Brawlers ---
    for brawler_id, brawler_obj in brawlers.items():
        sk = f"BRAWLER#{brawler_id}"
        expression, values = build_increment_expression(brawler_obj.stats)

        # Always set immutable metadata fields on first write (SET is idempotent)
        set_expr = "SET brawler_id = if_not_exists(brawler_id, :bid), brawler_name = if_not_exists(brawler_name, :bname)"
        values[":bid"]   = brawler_obj.id
        values[":bname"] = brawler_obj.name

        full_expr = f"{set_expr} {expression}" if expression else set_expr

        try:
            table.update_item(
                Key={"userid": userid, "SK": sk},
                UpdateExpression=full_expr,
                ExpressionAttributeValues=values,
            )
        except ClientError as e:
            print(f"[ERROR] updating brawler {brawler_id}: {e}")
            raise

    # --- Maps ---
    for map_name_sk, map_obj in maps.items():
        sk = f"MAP#{map_name_sk}"
        expression, values = build_increment_expression(map_obj.stats)

        set_expr = (
            "SET mode_id = if_not_exists(mode_id, :mid), "
            "mode_name = if_not_exists(mode_name, :mname), "
            "map_name = if_not_exists(map_name, :mapname)"
        )
        values[":mid"]     = map_obj.mode_id
        values[":mname"]   = map_obj.mode_name
        values[":mapname"] = map_obj.name

        full_expr = f"{set_expr} {expression}" if expression else set_expr

        try:
            table.update_item(
                Key={"userid": userid, "SK": sk},
                UpdateExpression=full_expr,
                ExpressionAttributeValues=values,
            )
        except ClientError as e:
            print(f"[ERROR] updating map {map_obj.name}: {e}")
            raise

    # --- Global stats  ---
    expression, values = build_increment_expression(global_stats)
    if expression:
        set_expr = "SET #t = if_not_exists(#t, :type_val)"
        values[":type_val"] = "stats"
        full_expr = f"{set_expr} {expression}"
        try:
            table.update_item(
                Key={"userid": userid, "SK": "GLOBAL_STATS"},
                UpdateExpression=full_expr,
                ExpressionAttributeValues=values, 
                ExpressionAttributeNames={"#t": "type"},
            )
        except ClientError as e:
            print(f"[ERROR] updating GLOBAL_STATS for {userid}: {e}")
            raise

     # --- All-players aggregate stats ---
    expression, values = build_increment_expression(global_stats)
    if expression:
        set_expr = "SET #t = if_not_exists(#t, :type_val)"
        values[":type_val"] = "stats"
        full_expr = f"{set_expr} {expression}"
        try:
            table.update_item(
            Key={"userid": "GLOBAL", "SK": "STATS"},
            UpdateExpression=full_expr,
            ExpressionAttributeValues=values,
            ExpressionAttributeNames={"#t": "type"},
            )
        except ClientError as e:
            print(f"[ERROR] updating GLOBAL STATS: {e}")
            raise

    # --- META (last battle time) ---
    # Use SET so last_battle_time is always overwritten with the newest value
    try:
        table.update_item(
            Key={"userid": userid, "SK": "META"},
            UpdateExpression="SET last_battle_time = :t",
            ExpressionAttributeValues={":t": latest_battle_time},
        )
    except ClientError as e:
        print(f"[ERROR] updating META for {userid}: {e}")
        raise

    print(f"[OK] DynamoDB updated for user {userid} (last battle: {latest_battle_time})")


# =========================
# CORE PROCESSOR
# =========================

def process(userid: str, data: dict, last_battle_time: str | None):
    maps: dict[str, Map] = {}
    brawlers: dict[str, Brawler] = {}
    global_stats = Stats() 
    latest_battle_time = last_battle_time
     

    for item in data.get("items", []):
        battle_time = item.get("battleTime")
        battle = item["battle"]
        event  = item["event"]
        map_name = event.get("map")

        if map_name is None:
            continue

        # Skip battles we have already processed
        if last_battle_time and battle_time <= last_battle_time:
            continue

        # Track the most recent battle seen this invocation
        if latest_battle_time is None or battle_time > latest_battle_time:
            latest_battle_time = battle_time

        

        result        = resolve_result(battle)
        match_type    = get_match_type(battle)
        trophy_change = battle.get("trophyChange", 0)
        star          = is_star_player(battle, userid)
        ranked        = match_type in (MatchType.SOLO_RANKED, MatchType.TEAM_RANKED)

        # --- Map ---
        
        sk = map_sk(map_name)
        if sk not in maps:
            maps[sk] = Map(event.get("modeId"), event.get("mode"), map_name, Stats())
        update_stats(maps[sk].stats, result, star, trophy_change, ranked)

        # --- Brawler ---
        brawler_id, brawler_name = extract_brawler(battle, userid)
        if brawler_id and brawler_id not in brawlers:
            brawlers[brawler_id] = Brawler(brawler_id, brawler_name, Stats())
        if brawler_id:
            update_stats(brawlers[brawler_id].stats, result, star, trophy_change, ranked)

        # --- Global ---
        update_stats(global_stats, result, star, trophy_change, ranked)

    if not maps and not brawlers:
        print(f"[INFO] No new battles for user {userid}")
        return

    update_data_in_the_db(userid, maps, brawlers, global_stats, latest_battle_time)


# =========================
# LAMBDA ENTRYPOINT
# =========================

def lambda_handler(event: dict, context):
    """
    Triggered by SQS. Each record body is expected to be a JSON object
    with at least a "userid" field (the Brawl Stars player tag, e.g. "#8J9J8PQ8G").
    """
    for record in event.get("Records", []):
        body = json.loads(record["body"])
        userid = body["userid"]  # e.g. "#8J9J8PQ8G"

        print(f"[INFO] Processing user {userid}")

        last_battle_time = get_last_battle_time(userid)
        data = fetch_battles(userid)
        process(userid, data, last_battle_time)