import json
import os
import boto3
from boto3.dynamodb.conditions import Key

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ["PLAYER_STATS_TABLE"])


def parse_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def build_player(item):
    player = {
        "userId": item.get("userid"),
        "type": item.get("type"),
    }

    ranked = {}
    if item.get("ranked_victories") is not None:
        ranked["victories"] = parse_int(item["ranked_victories"])
    if item.get("ranked_defeats") is not None:
        ranked["defeats"] = parse_int(item["ranked_defeats"])
    if item.get("ranked_draws") is not None:
        ranked["draws"] = parse_int(item["ranked_draws"])
    if ranked:
        player["ranked"] = ranked

    if item.get("star_player_count") is not None:
        player["star_player_count"] = parse_int(item["star_player_count"])

    trophies = {}
    if item.get("trophies_gained") is not None:
        trophies["gained"] = parse_int(item["trophies_gained"])
    if item.get("trophies_lost") is not None:
        trophies["lost"] = parse_int(item["trophies_lost"])
    if item.get("victories") is not None:
        trophies["victories"] = parse_int(item["victories"])
    if item.get("defeats") is not None:
        trophies["defeats"] = parse_int(item["defeats"])
    if item.get("draws") is not None:
        trophies["draws"] = parse_int(item["draws"])
    if trophies:
        player["trophies"] = trophies

    return player


def lambda_handler(event, context):
    players = []
    last_evaluated_key = None

    while True:
        kwargs = {
            "IndexName": "type-index",
            "KeyConditionExpression": Key("type").eq("stats"),
        }
        if last_evaluated_key:
            kwargs["ExclusiveStartKey"] = last_evaluated_key

        response = table.query(**kwargs)
        players.extend([build_player(item) for item in response.get("Items", [])])

        last_evaluated_key = response.get("LastEvaluatedKey")
        if not last_evaluated_key:
            break

    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(players),
    }