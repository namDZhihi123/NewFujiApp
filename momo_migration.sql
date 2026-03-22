-- Migration: Add MoMo payment fields to orders table
-- Run this SQL in your MySQL/phpMyAdmin to add MoMo tracking columns

-- Add MoMo tracking columns
ALTER TABLE orders ADD COLUMN momo_request_id VARCHAR(50) NULL;
ALTER TABLE orders ADD COLUMN momo_trans_id VARCHAR(50) NULL;

-- Update existing MOCK_TRANSFER orders to MOMO (if any)
UPDATE orders SET payment_method = 'MOMO' WHERE payment_method = 'MOCK_TRANSFER';

-- Update payment status from mock_paid to paid
UPDATE orders SET payment_status = 'paid' WHERE payment_status = 'mock_paid';
