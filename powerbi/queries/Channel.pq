// Sales channels with the limit for special discounts.
let
    Source = ReadCsv("channels.csv", {{"channel_id", Int64.Type}, {"channel_name", type text}, {"description", type text}, {"special_limit", Percentage.Type}}),
    Renamed = Table.RenameColumns(Source, {{"channel_name", "Channel"}, {"description", "Description"}, {"special_limit", "Special Discount Limit"}})
in
    Renamed
