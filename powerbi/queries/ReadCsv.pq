// Reads one CSV file, uses its first row as headers and sets the column types (US number and date formats).
(file as text, types as list) as table =>
let
    Source = Csv.Document(File.Contents(DataFolder & file), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed = Table.TransformColumnTypes(Headers, types, "en-US")
in
    Typed
