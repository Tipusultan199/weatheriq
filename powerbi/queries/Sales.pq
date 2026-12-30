// Sales by month, product, region and channel in US dollars.
// Discounts, costs and returns are positive numbers; the measures subtract them.
// Decimal numbers instead of the currency type: that type would round prices per unit to four digits.
let
    Keys = {{"month", type date}, {"sku_id", Int64.Type}, {"region_id", Int64.Type}, {"channel_id", Int64.Type}, {"units", Int64.Type}},
    AmountNames = {
        "list_sales", "trade_discount", "volume_discount", "promotions", "special_discount", "unapproved_discount", "rebates",
        "cash_discounts", "returns", "material_cost", "conversion_cost", "plant_overhead", "freight", "commission"
    },
    Amounts = List.Transform(AmountNames, each {_, type number}),
    Source = ReadCsv("sales.csv", Keys & Amounts)
in
    Source
