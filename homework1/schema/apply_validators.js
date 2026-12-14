// Applica i validatori $jsonSchema (strict, error) a studies, centers e sponsors. Il database di prova e' il valore predefinito.
const fs = require('fs');
const path = require('path');
const schemaDirectory = process.env.DBMS_SCHEMA_DIR || path.resolve('schema');
const databaseName = process.env.DBMS_DB || 'clinical_trials_validation_test';
const targetDb = db.getSiblingDB(databaseName);
const collectionNames = ['studies', 'centers', 'sponsors'];

// Legge tutti i file prima di modificare la configurazione del database.
const definitions = collectionNames.map((collectionName) => {
  const filePath = path.join(schemaDirectory, `${collectionName}.validator.json`);
  const validator = JSON.parse(fs.readFileSync(filePath, 'utf8'));
  if (!validator.$jsonSchema || validator.$jsonSchema.bsonType !== 'object') {
    throw new Error(`Validatore non valido: ${filePath}`);
  }
  return { collectionName, validator };
});

for (const { collectionName, validator } of definitions) {
  const options = {
    validator,
    validationLevel: 'strict',
    validationAction: 'error',
  };
  const existing = targetDb.getCollectionInfos({ name: collectionName });
  if (existing.length === 0) {
    targetDb.createCollection(collectionName, options);
  } else {
    const result = targetDb.runCommand({ collMod: collectionName, ...options });
    if (result.ok !== 1) {
      throw new Error(`Applicazione fallita per ${collectionName}: ${JSON.stringify(result)}`);
    }
  }
  const info = targetDb.getCollectionInfos({ name: collectionName })[0];
  if (info.options.validationLevel !== 'strict' ||
      info.options.validationAction !== 'error' ||
      !info.options.validator || !info.options.validator.$jsonSchema) {
    throw new Error(`Configurazione non confermata per ${collectionName}`);
  }
  print(`Validatore attivo: ${databaseName}.${collectionName} (strict, error)`);
}
