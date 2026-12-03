const database = db.getSiblingDB("clinical_trials_db");

print(database.studies.createIndex(
  { sponsorIds: 1 },
  { name: "idx_op5_sponsor_ids" }
));
