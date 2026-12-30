// Rebate statements by partner and quarter.
let
    Source = ReadCsv("rebates.csv", {
        {"quarter_start", type date}, {"partner_id", type text}, {"agreement_tier", type text}, {"earned_tier", type text}, {"status", type text},
        {"eligible_sales", type number}, {"accrued", type number}, {"earned", type number}, {"paid", type number}
    }),
    Renamed = Table.RenameColumns(Source, {{"agreement_tier", "Agreed Tier"}, {"earned_tier", "Reached Tier"}, {"status", "Status"}})
in
    Renamed
