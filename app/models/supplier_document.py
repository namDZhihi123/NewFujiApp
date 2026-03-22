"""Supplier Document model for certificates, contracts, etc."""

from app.extensions import db
from datetime import datetime


class SupplierDocument(db.Model):
    """Model for supplier documents (certificates, contracts, licenses)"""
    __tablename__ = 'supplier_documents'
    
    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    supplier_id = db.Column(db.BigInteger, db.ForeignKey('suppliers.id'), nullable=False)
    
    # Document info
    document_type = db.Column(db.String(50), nullable=False)  # certificate, contract, license, quality_report
    document_name = db.Column(db.String(255), nullable=False)
    file_path = db.Column(db.String(500), nullable=True)  # Path to uploaded file
    file_url = db.Column(db.String(500), nullable=True)  # Or external URL
    
    # Details
    issue_date = db.Column(db.Date, nullable=True)
    expiry_date = db.Column(db.Date, nullable=True)
    issuing_authority = db.Column(db.String(255), nullable=True)  # Cơ quan cấp
    description = db.Column(db.Text, nullable=True)
    
    # Status
    is_verified = db.Column(db.Boolean, default=False, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    
    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    supplier = db.relationship('Supplier', back_populates='documents')
    
    def __repr__(self):
        return f'<SupplierDocument {self.document_name} ({self.document_type})>'
    
    def to_dict(self):
        """Convert to dictionary"""
        return {
            'id': self.id,
            'supplier_id': self.supplier_id,
            'document_type': self.document_type,
            'document_name': self.document_name,
            'file_path': self.file_path,
            'file_url': self.file_url,
            'issue_date': self.issue_date.isoformat() if self.issue_date else None,
            'expiry_date': self.expiry_date.isoformat() if self.expiry_date else None,
            'issuing_authority': self.issuing_authority,
            'description': self.description,
            'is_verified': self.is_verified,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
    
    @property
    def is_expired(self):
        """Check if document is expired"""
        if not self.expiry_date:
            return False
        from datetime import date
        return self.expiry_date < date.today()
    
    @property
    def days_until_expiry(self):
        """Calculate days until expiry"""
        if not self.expiry_date:
            return None
        from datetime import date
        delta = self.expiry_date - date.today()
        return delta.days
    
    @staticmethod
    def get_document_types():
        """Get available document types"""
        return {
            'certificate': 'Giấy chứng nhận',
            'contract': 'Hợp đồng',
            'license': 'Giấy phép kinh doanh',
            'quality_report': 'Báo cáo chất lượng',
            'food_safety': 'Chứng nhận ATTP',
            'origin_cert': 'Giấy chứng nhận xuất xứ',
            'other': 'Khác'
        }
