"""Seed demo data: python -m app.seed"""

from sqlalchemy import select

from .db import Base, SessionLocal, engine
from .models import Role, Specialty, User

SPECIALTIES = [
    ("Cardiology", "Cardiovascular medicine",
     '(cardiology[MeSH Terms] OR "heart failure" OR "atrial fibrillation" OR "coronary artery disease") '
     'AND (randomized controlled trial[pt] OR cohort studies[MeSH Terms] OR meta-analysis[pt] OR guideline[pt])'),
    ("Endocrinology", "Diabetes, obesity and endocrine disorders",
     '("diabetes mellitus"[MeSH Terms] OR obesity[MeSH Terms] OR "thyroid diseases"[MeSH Terms]) '
     'AND (randomized controlled trial[pt] OR cohort studies[MeSH Terms] OR meta-analysis[pt] OR guideline[pt])'),
    ("Oncology", "Medical and surgical oncology",
     '(neoplasms[MeSH Terms]) AND (randomized controlled trial[pt] OR meta-analysis[pt] OR guideline[pt])'),
]

USERS = [
    ("Admin User", "admin@innovastat.example", Role.admin, None, "Platform administrator", ""),
    ("Sara Researcher", "sara@innovastat.example", Role.researcher, None, "Senior research methodologist", ""),
    ("Dr. Omar Cardio", "omar@example.org", Role.doctor, "Cardiology", "Consultant cardiologist",
     "heart failure, echocardiography"),
    ("Dr. Lina Heart", "lina@example.org", Role.doctor, "Cardiology", "Cardiology resident", "atrial fibrillation"),
    ("Dr. Youssef Endo", "youssef@example.org", Role.doctor, "Endocrinology", "Endocrinologist", "type 2 diabetes, GLP-1"),
    ("Dr. Mona Onco", "mona@example.org", Role.doctor, "Oncology", "Medical oncologist", "breast cancer"),
]


def seed() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.scalar(select(User).limit(1)):
            print("Database already has data; skipping seed.")
            return
        specs = {}
        for name, desc, query in SPECIALTIES:
            specs[name] = Specialty(name=name, description=desc, search_query=query)
            db.add(specs[name])
        db.flush()
        for name, email, role, spec, title, interests in USERS:
            db.add(User(name=name, email=email, role=role, specialty_id=specs[spec].id if spec else None,
                        title=title, research_interests=interests))
        db.commit()
        print("Seeded demo specialties and users.")


if __name__ == "__main__":
    seed()
