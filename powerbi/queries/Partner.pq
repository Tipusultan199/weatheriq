// Rebate partners: distributors and direct accounts. All names are invented.
let
    Source = ReadCsv("partners.csv", {{"partner_id", type text}, {"partner", type text}, {"partner_type", type text}, {"state", type text}}),
    Renamed = Table.RenameColumns(Source, {{"partner", "Partner"}, {"partner_type", "Partner Type"}, {"state", "State Code"}})
in
    Renamed
