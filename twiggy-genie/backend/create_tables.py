from database import Base, engine

import models


def create_tables():

    Base.metadata.create_all(bind=engine)

    print("All 12 tables created successfully in Neon!")


if __name__ == "__main__":

    create_tables()