
from app.database import Base, engine
from app import model

Base.metadata.create_all(bind=engine)

print("Snip tables created successfully!")
