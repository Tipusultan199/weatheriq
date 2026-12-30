// 50 products. Names and sizes come from public DuPont product pages.
let
    Source = ReadCsv("products.csv", {
        {"sku_id", Int64.Type}, {"sku_code", type text}, {"product_name", type text}, {"product_line", type text}, {"family_id", Int64.Type},
        {"unit", type text}, {"width_in", type number}, {"length_ft", type number}, {"coverage_sqft", type number}
    }),
    Renamed = Table.RenameColumns(Source, {
        {"sku_code", "SKU"}, {"product_name", "Product"}, {"product_line", "Product Line"}, {"unit", "Unit"},
        {"width_in", "Width (in)"}, {"length_ft", "Length (ft)"}, {"coverage_sqft", "Coverage (sq ft)"}
    })
in
    Renamed
