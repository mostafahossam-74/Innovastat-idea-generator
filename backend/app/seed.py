"""Set up data.

    python -m app.seed                                    # demo specialties and accounts (shared demo password)
    python -m app.seed --admin you@company.com "Your Name"  # first real admin; prints a set-password link
"""

import sys

from sqlalchemy import select

from . import auth
from .config import get_settings
from .db import SessionLocal, migrate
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
    migrate()
    password = get_settings().seed_demo_password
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
                        title=title, research_interests=interests, password_hash=auth.hash_password(password)))
        db.commit()
        print(f"Seeded demo specialties and users. Demo password for every account: {password}")


def create_admin(email: str, name: str) -> None:
    migrate()
    with SessionLocal() as db:
        email = email.strip().lower()
        if db.scalar(select(User).where(User.email == email)):
            sys.exit(f"{email} already exists.")
        user = User(name=name, email=email, role=Role.admin)
        db.add(user)
        db.flush()
        token = auth.issue_token(db, user, "invite")
        db.commit()
    print(f"Admin created. Set the password here:\n{get_settings().app_base_url.rstrip('/')}/#/set-password?token={token}&kind=invite")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--admin":
        create_admin(sys.argv[2], sys.argv[3])
    else:
        seed()
