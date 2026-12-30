// Steps from last year's to this year's gross profit, in the order of the chart.
let
    Steps = {
        "Last year", "Volume", "Mix", "List price", "Standard discounts", "Special discounts", "Rebates and cash discounts", "Returns",
        "Material cost", "Conversion and overhead"
    },
    Source = Table.FromColumns({Steps, {1..List.Count(Steps)}}, type table [Bridge Step = text, Step Order = Int64.Type])
in
    Source
