// The same forecast for all products together. Interval limits of families must not be added up.
let
    Source = ReadCsv("forecast_total.csv", {
        {"month", type date}, {"units", Int64.Type},
        {"low_80", Int64.Type}, {"high_80", Int64.Type}, {"low_95", Int64.Type}, {"high_95", Int64.Type}
    })
in
    Source
