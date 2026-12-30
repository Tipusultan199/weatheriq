// Steps from list sales to contribution, in the order of the chart.
let
    Steps = {
        "List sales", "Trade discount", "Volume discount", "Promotions", "Special discounts", "Rebates", "Cash discounts", "Returns",
        "Material", "Conversion", "Plant overhead", "Freight", "Commission"
    },
    Source = Table.FromColumns({Steps, {1..List.Count(Steps)}}, type table [Waterfall Step = text, Step Order = Int64.Type])
in
    Source
