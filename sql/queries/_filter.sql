(CAST(:family AS text) IS NULL OR family = CAST(:family AS text))
AND (CAST(:region AS text) IS NULL OR region = CAST(:region AS text))
AND (CAST(:channel AS text) IS NULL OR channel = CAST(:channel AS text))
