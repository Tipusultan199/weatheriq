-- Forecast of one model for the next 12 months with its 80% and 95% ranges. The forecasting step stores it in mart.forecast.
SELECT month, forecast, lo80, hi80, lo95, hi95
FROM mart.forecast
WHERE split = 'future' AND model = :model AND family = :family
ORDER BY month
