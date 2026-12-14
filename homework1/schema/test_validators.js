// Prova i validatori $jsonSchema sul database di prova con inserimenti validi e non validi e salva gli esiti in JSON.
const fs = require('fs');

const databaseName = process.env.DBMS_DB || 'clinical_trials_validation_test';
const resultsPath = process.env.DBMS_RESULTS_PATH || '/tmp/dbms-schema/validation_results.json';
const targetDb = db.getSiblingDB(databaseName);

const TEST_IDS = {
  centers: ['TEST_C_VALID_1', 'TEST_C_NO_GEO', 'TEST_C_BAD_LAT'],
  sponsors: ['TEST_S_VALID_1', 'TEST_S_NO_NAME'],
  studies: [
    'NCT99990001',
    'NCT99990002',
    'ERRATO_TEST',
    'NCT99990003',
    'NCT99990004',
  ],
};

function assertValidatorsActive() {
  for (const name of ['studies', 'centers', 'sponsors']) {
    const info = targetDb.getCollectionInfos({ name })[0];
    if (!info || !info.options || !info.options.validator || !info.options.validator.$jsonSchema) {
      throw new Error(`Validatore $jsonSchema non attivo su ${databaseName}.${name}`);
    }
    if (info.options.validationLevel !== 'strict' || info.options.validationAction !== 'error') {
      throw new Error(`Configurazione non strict/error su ${databaseName}.${name}`);
    }
  }
}

function cleanupTestFixtures() {
  targetDb.studies.deleteMany({ _id: { $in: TEST_IDS.studies } });
  targetDb.centers.deleteMany({ _id: { $in: TEST_IDS.centers } });
  targetDb.sponsors.deleteMany({ _id: { $in: TEST_IDS.sponsors } });
}

function makeValidCenter(id) {
  return {
    _id: id,
    facility: 'Test Clinical Research Center',
    city: 'Roma',
    state: 'Lazio',
    zip: '00100',
    country: 'Italy',
    geoPoint: {
      type: 'Point',
      coordinates: [12.4964, 41.9028],
    },
  };
}

function makeValidSponsor(id) {
  return {
    _id: id,
    name: 'Test Pharma Corporation',
    class: 'INDUSTRY',
    nameKey: 'testpharma',
  };
}

function makeValidStudy(id) {
  return {
    _id: id,
    conditionSearchTerms: ['vitiligo', 'hypopigmentation'],
    sponsorIds: ['TEST_S_VALID_1'],
    hasResults: false,
    protocolSection: {
      identificationModule: {
        briefTitle: 'Studio sintetico di prova per validazione schema',
      },
      statusModule: {
        overallStatus: 'RECRUITING',
        studyFirstPostDateStruct: {
          date: new Date('2026-01-15T00:00:00Z'),
          type: 'ACTUAL',
          datePrecision: 'DAY',
        },
        completionDateStruct: {
          date: new Date('2027-06-01T00:00:00Z'),
          type: 'ESTIMATED',
          datePrecision: 'MONTH',
        },
      },
      designModule: {
        studyType: 'INTERVENTIONAL',
        phases: ['PHASE2'],
        enrollmentInfo: {
          count: Int32(120),
          type: 'ESTIMATED',
        },
      },
      conditionsModule: {
        conditions: ['Vitiligo'],
      },
      contactsLocationsModule: {
        locations: [
          {
            centerId: 'TEST_C_VALID_1',
            facility: 'Test Clinical Research Center',
            city: 'Roma',
            country: 'Italy',
            status: 'RECRUITING',
          },
        ],
      },
      sponsorCollaboratorsModule: {
        leadSponsor: {
          sponsorId: 'TEST_S_VALID_1',
          name: 'Test Pharma Corporation',
          class: 'INDUSTRY',
        },
      },
    },
  };
}

function collectOperators(node, out = new Set()) {
  if (!node || typeof node !== 'object') return out;
  if (typeof node.operatorName === 'string') out.add(node.operatorName);
  for (const key of Object.keys(node)) {
    const val = node[key];
    if (Array.isArray(val)) {
      for (const item of val) collectOperators(item, out);
    } else if (val && typeof val === 'object') {
      collectOperators(val, out);
    }
  }
  return out;
}

function extractError(err) {
  const writeErr = Array.isArray(err.writeErrors) && err.writeErrors.length > 0
    ? err.writeErrors[0]
    : null;
  const code = err.code ?? (writeErr ? writeErr.code : null);
  const codeName = err.codeName ?? (code === 121 ? 'DocumentValidationFailure' : null);
  const message = err.message || (writeErr ? writeErr.errmsg : String(err));
  const errInfo = err.errInfo ?? (writeErr ? writeErr.errInfo : null);
  const operators = Array.from(collectOperators(errInfo));
  return { code, codeName, message, operators, errInfo };
}

assertValidatorsActive();
cleanupTestFixtures();

// Costruzione fixture positive e negative
const centerNoGeo = makeValidCenter('TEST_C_NO_GEO');
delete centerNoGeo.geoPoint;

const studyNoCompletion = makeValidStudy('NCT99990002');
delete studyNoCompletion.protocolSection.statusModule.completionDateStruct;

const studyBadNct = makeValidStudy('ERRATO_TEST');

const studyNegCount = makeValidStudy('NCT99990003');
studyNegCount.protocolSection.designModule.enrollmentInfo.count = Int32(-5);

const studyBadLocStatus = makeValidStudy('NCT99990004');
studyBadLocStatus.protocolSection.contactsLocationsModule.locations[0].status = 'STATO_INVENTATO';

const centerBadLat = makeValidCenter('TEST_C_BAD_LAT');
centerBadLat.geoPoint.coordinates = [12.4964, 95];

const sponsorNoName = makeValidSponsor('TEST_S_NO_NAME');
delete sponsorNoName.name;

const cases = [
  // Casi positivi (prima centro e sponsor, poi studio)
  {
    name: 'centro_valido_completo',
    collection: 'centers',
    expectValid: true,
    note: 'Documento completo con coordinate GeoJSON valide',
    doc: makeValidCenter('TEST_C_VALID_1'),
  },
  {
    name: 'centro_valido_senza_coordinate',
    collection: 'centers',
    expectValid: true,
    note: 'Verifica geoPoint facoltativo',
    doc: centerNoGeo,
  },
  {
    name: 'sponsor_valido_completo',
    collection: 'sponsors',
    expectValid: true,
    note: 'Anagrafica sponsor completa',
    doc: makeValidSponsor('TEST_S_VALID_1'),
  },
  {
    name: 'studio_valido_completo',
    collection: 'studies',
    expectValid: true,
    note: 'Studio completo con date BSON, copie anagrafiche e campi derivati',
    doc: makeValidStudy('NCT99990001'),
  },
  {
    name: 'studio_valido_senza_data_fine',
    collection: 'studies',
    expectValid: true,
    note: 'Verifica vincolo non imposto: completionDateStruct facoltativa',
    doc: studyNoCompletion,
  },
  // Casi negativi isolati
  {
    name: 'studio_codice_nct_errato',
    collection: 'studies',
    expectValid: false,
    expectedRule: 'pattern',
    note: '_id impostato a ERRATO_TEST',
    doc: studyBadNct,
  },
  {
    name: 'studio_partecipanti_negativi',
    collection: 'studies',
    expectValid: false,
    expectedRule: 'minimum',
    note: 'enrollmentInfo.count impostato a -5',
    doc: studyNegCount,
  },
  {
    name: 'studio_stato_centro_errato',
    collection: 'studies',
    expectValid: false,
    expectedRule: 'enum',
    note: 'locations[0].status impostato a STATO_INVENTATO',
    doc: studyBadLocStatus,
  },
  {
    name: 'centro_latitudine_fuori_intervallo',
    collection: 'centers',
    expectValid: false,
    expectedRule: 'maximum',
    note: 'geoPoint.coordinates[1] impostato a 95',
    doc: centerBadLat,
  },
  {
    name: 'sponsor_privo_di_nome',
    collection: 'sponsors',
    expectValid: false,
    expectedRule: 'required',
    note: 'Rimozione del campo obbligatorio name',
    doc: sponsorNoName,
  },
];

const results = [];
let failures = 0;

for (const tc of cases) {
  const entry = {
    case: tc.name,
    collection: tc.collection,
    expected: tc.expectValid ? 'ACCEPTED' : `REJECTED (${tc.expectedRule})`,
    note: tc.note,
    documentId: tc.doc._id,
  };

  try {
    targetDb.getCollection(tc.collection).insertOne(tc.doc);
    entry.actual = 'ACCEPTED';
    entry.passed = tc.expectValid === true;
  } catch (err) {
    const info = extractError(err);
    entry.actual = 'REJECTED';
    entry.error = info;
    const isCode121 = info.code === 121;
    const hasExpectedRule = !tc.expectedRule || info.operators.includes(tc.expectedRule);
    entry.passed = tc.expectValid === false && isCode121 && hasExpectedRule;
  }

  if (!entry.passed) failures += 1;
  results.push(entry);

  const statusLabel = entry.passed ? 'PASS' : 'FAIL';
  if (entry.actual === 'ACCEPTED') {
    print(`[${statusLabel}] ${tc.name} (${tc.collection}) -> ACCETTATO`);
  } else {
    print(
      `[${statusLabel}] ${tc.name} (${tc.collection}) -> RIFIUTATO ` +
      `(code=${entry.error.code}, operators=${entry.error.operators.join(',')})`
    );
  }
}

const report = {
  executedAt: new Date(),
  database: databaseName,
  totalCases: results.length,
  passedCases: results.length - failures,
  failedCases: failures,
  results,
};

const serialized = typeof EJSON !== 'undefined'
  ? EJSON.stringify(report, null, 2)
  : JSON.stringify(report, null, 2);

fs.writeFileSync(resultsPath, serialized, 'utf8');
print(`\nRiepilogo: ${report.passedCases}/${report.totalCases} casi superati. Dettagli salvati in ${resultsPath}`);

if (failures > 0) {
  quit(1);
}