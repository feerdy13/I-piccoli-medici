const database = db.getSiblingDB("clinical_trials_db");

print(database.studies.createIndex(
  {
    "protocolSection.contactsLocationsModule.locations.country": 1,
    "protocolSection.contactsLocationsModule.locations.city": 1,
    "protocolSection.contactsLocationsModule.locations.status": 1
  },
  { name: "idx_op4_location" }
));
