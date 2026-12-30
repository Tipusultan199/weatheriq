// Calendar from the first year with sales to the end of the year after the last month with sales.
// Period is relative to that last month, so the report needs no change when new data arrives.
let
    FirstMonth = List.Min(Sales[month]),
    LastMonth = List.Max(Sales[month]),
    Start = #date(Date.Year(FirstMonth), 1, 1),
    End = #date(Date.Year(LastMonth) + 1, 12, 31),
    Days = List.Dates(Start, Duration.Days(End - Start) + 1, #duration(1, 0, 0, 0)),
    Dates = Table.FromColumns({Days}, type table [Date = date]),
    Month = Table.AddColumn(Dates, "Month", each Date.StartOfMonth([Date]), type date),
    YearMonth = Table.AddColumn(Month, "Year Month", each Date.ToText([Date], "yyyy-MM"), type text),
    Quarter = Table.AddColumn(YearMonth, "Quarter", each Text.From(Date.Year([Date])) & " Q" & Text.From(Date.QuarterOfYear([Date])), type text),
    Year = Table.AddColumn(Quarter, "Year", each Text.From(Date.Year([Date])), type text),
    MonthsAgo = Table.AddColumn(
        Year, "Months Ago", each 12 * (Date.Year(LastMonth) - Date.Year([Date])) + Date.Month(LastMonth) - Date.Month([Date]), Int64.Type
    ),
    Period = Table.AddColumn(
        MonthsAgo, "Period",
        each
            if [Months Ago] < -12 then "Later"
            else if [Months Ago] < 0 then "Next 12 months"
            else if [Months Ago] < 12 then "Last 12 months"
            else if [Months Ago] < 24 then "Prior 12 months"
            else "Earlier",
        type text
    ),
    PeriodOrder = Table.AddColumn(
        Period, "Period Order", each List.PositionOf({"Last 12 months", "Prior 12 months", "Earlier", "Next 12 months", "Later"}, [Period]), Int64.Type
    ),
    HasSales = Table.AddColumn(PeriodOrder, "Has Sales", each [Months Ago] >= 0, type logical)
in
    HasSales
