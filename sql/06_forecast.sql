DROP TABLE IF EXISTS mart.forecast, mart.forecast_scores, mart.forecast_importance CASCADE;
CREATE TABLE mart.forecast (
    split text NOT NULL, origin date NOT NULL, family text NOT NULL, month date NOT NULL, horizon smallint NOT NULL,
    forecast double precision NOT NULL, model text NOT NULL, actual double precision, lo80 double precision, hi80 double precision,
    lo95 double precision, hi95 double precision, PRIMARY KEY (split, model, family, month)
);
CREATE TABLE mart.forecast_scores (
    split text NOT NULL, model text NOT NULL, family text NOT NULL, mae double precision, rmse double precision, wape double precision,
    bias double precision, n integer, PRIMARY KEY (split, model, family)
);
CREATE TABLE mart.forecast_importance (feature text PRIMARY KEY, importance double precision NOT NULL);

COMMENT ON TABLE mart.forecast IS 'Forecasts of monthly units by product family for the test period and for the next 12 months.';
COMMENT ON COLUMN mart.forecast.split IS 'test or future';
COMMENT ON COLUMN mart.forecast.origin IS 'Last month the model was allowed to see';
COMMENT ON COLUMN mart.forecast.family IS 'Product family or Total';
COMMENT ON COLUMN mart.forecast.month IS 'Forecast month';
COMMENT ON COLUMN mart.forecast.horizon IS 'Months ahead';
COMMENT ON COLUMN mart.forecast.forecast IS 'Forecast units';
COMMENT ON COLUMN mart.forecast.model IS 'Model';
COMMENT ON COLUMN mart.forecast.actual IS 'Units sold; empty for the future';
COMMENT ON COLUMN mart.forecast.lo80 IS 'Lower end of the 80% range';
COMMENT ON COLUMN mart.forecast.hi80 IS 'Upper end of the 80% range';
COMMENT ON COLUMN mart.forecast.lo95 IS 'Lower end of the 95% range';
COMMENT ON COLUMN mart.forecast.hi95 IS 'Upper end of the 95% range';
COMMENT ON TABLE mart.forecast_scores IS 'Errors of each model by period and product family.';
COMMENT ON COLUMN mart.forecast_scores.split IS 'validation or test';
COMMENT ON COLUMN mart.forecast_scores.model IS 'Model';
COMMENT ON COLUMN mart.forecast_scores.family IS 'Product family, All families or Total';
COMMENT ON COLUMN mart.forecast_scores.mae IS 'Mean absolute error, units';
COMMENT ON COLUMN mart.forecast_scores.rmse IS 'Root mean squared error, units';
COMMENT ON COLUMN mart.forecast_scores.wape IS 'Sum of absolute errors divided by the sum of actual units';
COMMENT ON COLUMN mart.forecast_scores.bias IS 'Sum of errors divided by the sum of actual units; above zero means too high';
COMMENT ON COLUMN mart.forecast_scores.n IS 'Number of forecasts';
COMMENT ON TABLE mart.forecast_importance IS 'How far each input moves the XGBoost forecast up or down.';
COMMENT ON COLUMN mart.forecast_importance.feature IS 'Input of the model';
COMMENT ON COLUMN mart.forecast_importance.importance IS 'Mean absolute contribution to the logarithm of the forecast (TreeSHAP)';
