"""Set up data.

    python -m app.seed                                    # demo specialties, team and clients (shared demo password)
    python -m app.seed --admin you@company.com "Your Name"  # first real admin; prints a set-password link
"""

import sys

from sqlalchemy import select

from . import auth
from .config import get_settings
from .db import SessionLocal, migrate
from .models import Plan, Role, Specialty, Subscription, SubscriptionStatus, User, utcnow

FILTER = " AND (randomized controlled trial[pt] OR cohort studies[MeSH Terms] OR meta-analysis[pt] OR guideline[pt])"
DATASETS = "NHANES\nUK Biobank\nGlobal Burden of Disease (GBD)\nWHO Global Health Observatory\nMIMIC-IV"

# name, parent, description, PubMed query, guideline bodies, coordinator e-mail
SPECIALTIES = [
    ("Cardiology", None, "Cardiovascular medicine",
     '(cardiology[MeSH Terms] OR "heart failure" OR "atrial fibrillation" OR "coronary artery disease")' + FILTER,
     "European Society of Cardiology (ESC)\nACC/AHA\nNICE", "sara@innovastat.example"),
    ("Heart failure", "Cardiology", "Heart failure and cardiomyopathies",
     '("heart failure"[MeSH Terms] OR cardiomyopathies[MeSH Terms])' + FILTER,
     "ESC Heart Failure Association\nHeart Failure Society of America", None),
    ("Endocrinology", None, "Diabetes, obesity and endocrine disorders",
     '("diabetes mellitus"[MeSH Terms] OR obesity[MeSH Terms] OR "thyroid diseases"[MeSH Terms])' + FILTER,
     "American Diabetes Association (ADA)\nEASD\nEndocrine Society", "sara@innovastat.example"),
    ("Oncology", None, "Medical and surgical oncology",
     "(neoplasms[MeSH Terms]) AND (randomized controlled trial[pt] OR meta-analysis[pt] OR guideline[pt])",
     "ESMO\nASCO\nNCCN", "admin@innovastat.example"),
]

STAFF = [
    ("Admin User", "admin@innovastat.example", Role.admin, "Platform administrator"),
    ("Sara Coordinator", "sara@innovastat.example", Role.coordinator, "Project coordinator"),
    ("Prof. Hany Supervisor", "hany@innovastat.example", Role.supervisor, "Scientific supervisor"),
]

# name, e-mail, title, interests, specialties, subscribed?
CLIENTS = [
    ("Dr. Omar Cardio", "omar@example.org", "Consultant cardiologist", "heart failure, echocardiography", ["Cardiology"], True),
    ("Dr. Lina Heart", "lina@example.org", "Cardiology fellow", "atrial fibrillation", ["Heart failure"], True),
    ("Dr. Youssef Endo", "youssef@example.org", "Endocrinologist", "type 2 diabetes, GLP-1", ["Endocrinology"], True),
    ("Dr. Mona Onco", "mona@example.org", "Medical oncologist", "breast cancer", ["Oncology"], False),
]


def seed() -> None:
    migrate()
    password = auth.hash_password(get_settings().seed_demo_password)
    with SessionLocal() as db:
        if db.scalar(select(User).limit(1)):
            print("Database already has data; skipping seed.")
            return
        people = {}
        for name, email, role, title in STAFF:
            people[email] = User(name=name, email=email, role=role, title=title, password_hash=password)
            db.add(people[email])
        db.flush()
        specs = {}
        for name, parent, desc, query, bodies, coordinator in SPECIALTIES:
            specs[name] = Specialty(name=name, parent=specs.get(parent), description=desc, search_query=query,
                                    guideline_sources=bodies, datasets=DATASETS,
                                    coordinator_id=people[coordinator].id if coordinator else None)
            db.add(specs[name])
        # Prices are placeholders: set the real ones (and the Stripe price ids) on the Plans page.
        monthly = Plan(name="Monthly", interval="month", price_cents=0)
        db.add_all([monthly, Plan(name="Annual", interval="year", price_cents=0)])
        db.flush()
        for name, email, title, interests, spec_names, subscribed in CLIENTS:
            u = User(name=name, email=email, role=Role.client, title=title, research_interests=interests,
                     password_hash=password, specialties=[specs[s] for s in spec_names],
                     next_report_at=utcnow() if subscribed else None)
            u.subscription = Subscription(plan_id=monthly.id, status=SubscriptionStatus.active if subscribed
                                          else SubscriptionStatus.incomplete)
            db.add(u)
        db.commit()
        print(f"Seeded demo data. Demo password for every account: {get_settings().seed_demo_password}")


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
