import json
import os
import boto3
from boto3.dynamodb.conditions import Key
from decimal import Decimal

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ["PLAYER_STATS_TABLE"])


def parse_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
    

class DecimalEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, Decimal):
            return int(obj) if obj % 1 == 0 else float(obj)
        return super().default(obj)


def _copy_fields(item, field_map):
    """Copy fields from item into a new dict, renaming keys via field_map.
    field_map: {source_key: dest_key}
    """
    return {dest: item[src] for src, dest in field_map.items() if item.get(src) is not None}


def _build_stats(item):
    """Build the shared stats block (trophies + ranked) from an item."""
    trophies = _copy_fields(item, {
        "victories":      "victories",
        "defeats":        "defeats",
        "draws":          "draws",
        "trophies_gained": "gained",
        "trophies_lost":  "lost",
    })
    ranked = _copy_fields(item, {
        "ranked_victories": "victories",
        "ranked_defeats":   "defeats",
        "ranked_draws":     "draws",
    })

    if not (ranked or trophies):
        return None

    stats = {"ranked": ranked, "trophies": trophies}
    if item.get("star_player_count") is not None:
        stats["star_player_count"] = parse_int(item["star_player_count"])
    return stats


def build_brawler(item):
    brawler = _copy_fields(item, {
        "brawler_id":   "id",
        "brawler_name": "name",
    })
    stats = _build_stats(item)
    if stats:
        brawler["stats"] = stats
    return brawler


def build_map(item):
    map_item = _copy_fields(item, {"map_name": "name"})
    mode = _copy_fields(item, {
        "mode_id":   "id",
        "mode_name": "name",
    })
    if mode:
        map_item["mode"] = mode
    stats = _build_stats(item)
    if stats:
        map_item["stats"] = stats
    return map_item

def query_by_sk_prefix(userid, prefix, last_key=None):
    kwargs = {
        "KeyConditionExpression": Key("userid").eq(userid) & Key("SK").begins_with(prefix),
    }
    if last_key:
        kwargs["ExclusiveStartKey"] = last_key
    return table.query(**kwargs)


def lambda_handler(event, context):
    userid = event["pathParameters"]["userid"]

    brawlers = []
    maps = []

    for prefix, target_list, builder in [
        ("BRAWLER#", brawlers, build_brawler),
        ("MAP#", maps, build_map),
    ]:
        last_evaluated_key = None
        while True:
            response = query_by_sk_prefix(userid, prefix, last_evaluated_key)
            target_list.extend([builder(item) for item in response.get("Items", [])])
            last_evaluated_key = response.get("LastEvaluatedKey")
            if not last_evaluated_key:
                break

    if not brawlers and not maps:
        return {
            "statusCode": 404,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"message": f"Player {userid} not found"}, cls=DecimalEncoder),
        }

    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps({
        "id": userid,
        "brawlers": brawlers,
        "maps": maps,
        }, cls=DecimalEncoder),
    }