"""Supplier repository"""

from app.repositories import BaseRepository
from app.models.supplier import Supplier
from app.extensions import db
from typing import Optional, List


class SupplierRepository(BaseRepository):
    """Repository for Supplier operations"""
    
    def __init__(self, db_session=None):
        super().__init__(Supplier)
        self.db_session = db_session
    
    def get_all_active(self) -> List[Supplier]:
        """Get all active suppliers"""
        return self.model.query.filter_by(is_active=True).order_by(self.model.name).all()
    
    def get_all_suppliers(self, include_inactive: bool = False) -> List[Supplier]:
        """Get all suppliers with optional inactive"""
        query = self.model.query.order_by(self.model.name)
        if not include_inactive:
            query = query.filter_by(is_active=True)
        return query.all()
    
    def get_by_name(self, name: str) -> Optional[Supplier]:
        """Get supplier by name"""
        return self.model.query.filter_by(name=name).first()
    
    def search(self, keyword: str) -> List[Supplier]:
        """Search suppliers by name or country"""
        search_term = f'%{keyword}%'
        return self.model.query.filter(
            db.or_(
                self.model.name.ilike(search_term),
                self.model.country.ilike(search_term)
            )
        ).order_by(self.model.name).all()
    
    def create_supplier(self, name: str, phone: str = None, address: str = None, 
                       country: str = None) -> Supplier:
        """Create a new supplier"""
        supplier = Supplier(
            name=name,
            phone=phone,
            address=address,
            country=country,
            is_active=True
        )
        db.session.add(supplier)
        db.session.flush()
        return supplier
    
    def update_supplier(self, supplier_id: int, **kwargs) -> Optional[Supplier]:
        """Update supplier"""
        supplier = self.get_by_id(supplier_id)
        if supplier:
            for key, value in kwargs.items():
                if hasattr(supplier, key):
                    setattr(supplier, key, value)
        return supplier
    
    def toggle_active(self, supplier_id: int) -> Optional[Supplier]:
        """Toggle supplier active status"""
        supplier = self.get_by_id(supplier_id)
        if supplier:
            supplier.is_active = not supplier.is_active
        return supplier


# Global instance
supplier_repo = SupplierRepository()
