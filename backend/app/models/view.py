from sqlalchemy import Column, ForeignKey, Integer, String, UniqueConstraint

from app.database.base import Base


class SavedView(Base):
    """A named filter that everyone in the workspace can open."""

    __tablename__ = "saved_views"
    __table_args__ = (UniqueConstraint("org_id", "path", "name", name="uq_saved_views_org_path_name"),)

    id = Column(Integer, primary_key=True)
    organization_id = Column("org_id", String(255), ForeignKey("organizations.id"), nullable=False)
    path = Column(String(64), nullable=False)
    name = Column(String(40), nullable=False)
    # The filters, as the query part of the page address.
    search = Column(String(500), nullable=False)
