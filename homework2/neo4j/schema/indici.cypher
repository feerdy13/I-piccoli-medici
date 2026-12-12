CREATE INDEX centro_paese_citta IF NOT EXISTS
FOR (c:Centro)
ON (c.country, c.city);
