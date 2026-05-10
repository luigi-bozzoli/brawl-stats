output "player_stats_table_name" {
  value = aws_dynamodb_table.player_stats.name
}

output "player_stats_table_arn" {
  value = aws_dynamodb_table.player_stats.arn
}
