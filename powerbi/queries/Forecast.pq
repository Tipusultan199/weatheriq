// Unit forecast for the next 12 months by product family, with 80% and 95% intervals.
let
    Source = ReadCsv("forecast.csv", {
        {"month", type date}, {"family_id", Int64.Type}, {"units", Int64.Type},
        {"low_80", Int64.Type}, {"high_80", Int64.Type}, {"low_95", Int64.Type}, {"high_95", Int64.Type}
    })
in
    Source
