"""Employee Attrition Prediction System (CS6180 - Advanced Software Engineering).

Layering:
    ui/              presentation layer (Streamlit)
    service.py       application layer: use cases and access control
    validation.py    domain rules for employee data
    importer.py      bulk import of employee records
    predictor.py     adapter to the pretrained model (trained outside this project)
    recommendations.py  documented retention rule set
    db.py / repository.py   data access layer (SQLite)
"""

__version__ = "1.0.0"
