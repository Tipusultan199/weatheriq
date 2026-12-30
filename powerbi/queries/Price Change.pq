// Values for the price slicer: -10% to +10% in steps of half a percent.
let
    Steps = List.Transform({-20..20}, each Number.Round(_ * 0.005, 3)),
    Source = Table.FromColumns({Steps}, type table [Price Change = Percentage.Type])
in
    Source
