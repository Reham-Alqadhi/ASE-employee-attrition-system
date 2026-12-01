# Model artifact

The prediction model is **trained outside this project**. This folder holds only the
artifact that the data-science work exports, and the contract the application expects.

`model.json`:

```json
{
  "version": "hr-attrition-1.0",
  "intercept": -0.9,
  "weights": {
    "age": -0.16,
    "monthly_income": -0.36,
    "years_at_company": -0.25,
    "job_satisfaction": -0.32,
    "overtime": 0.50,
    "distance_from_home": 0.18
  }
}
```

If the file is absent the application loads the documented stub model
(`attrition.predictor.StubModel`), so the system, the tests and the CI pipeline run
without it. Replacing the artifact changes nothing else in the system: that is the
purpose of the adapter in `src/attrition/predictor.py`.
