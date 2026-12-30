// Budget by month, product family and region.
let
    Source = ReadCsv("budget.csv", {
        {"month", type date}, {"family_id", Int64.Type}, {"region_id", Int64.Type},
        {"net_sales", type number}, {"gross_profit", type number}, {"units", Int64.Type}
    })
in
    Source
