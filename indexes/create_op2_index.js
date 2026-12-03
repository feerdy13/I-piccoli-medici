const database = db.getSiblingDB("clinical_trials_db");

print(database.studies.createIndex(
  {
    conditionSearchTerms: 1,
    "protocolSection.statusModule.overallStatus": 1,
    "protocolSection.statusModule.studyFirstPostDateStruct.date": -1,
    _id: 1,
    "protocolSection.designModule.enrollmentInfo.count": 1
  },
  { name: "idx_op2_esr" }
));
