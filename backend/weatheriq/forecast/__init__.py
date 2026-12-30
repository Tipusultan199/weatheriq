"""Twelve-month demand forecast per product family, with rolling validation and one untouched test year."""

HORIZON = 12
MODELS = ["Seasonal naive", "SARIMA", "Prophet", "XGBoost", "Average"]
