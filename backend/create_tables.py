from database import Base, engine

import models
import order_models


def create_tables():

    Base.metadata.create_all(bind=engine)

    print("Database tables created or already exist in Neon.")


if __name__ == "__main__":

    create_tables()