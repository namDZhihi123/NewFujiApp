"""MoMo Payment Service"""

import hashlib
import hmac
import uuid
import requests
from flask import current_app, url_for


class MoMoService:
    """Service for MoMo payment integration"""
    
    @staticmethod
    def get_config():
        """Get MoMo configuration from app config"""
        return {
            'partner_code': current_app.config.get('MOMO_PARTNER_CODE', ''),
            'access_key': current_app.config.get('MOMO_ACCESS_KEY', ''),
            'secret_key': current_app.config.get('MOMO_SECRET_KEY', ''),
            'endpoint': current_app.config.get('MOMO_ENDPOINT'),
            'query_endpoint': current_app.config.get('MOMO_QUERY_ENDPOINT')
        }
    
    @staticmethod
    def generate_signature(raw_signature: str, secret_key: str) -> str:
        """Generate HMAC-SHA256 signature"""
        return hmac.new(
            secret_key.encode('utf-8'),
            raw_signature.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
    
    @staticmethod
    def create_payment_request(order_id: str, amount: int, order_info: str,
                                return_url: str = None, notify_url: str = None) -> dict:
        """
        Create MoMo payment request
        
        Args:
            order_id: Unique order ID
            amount: Payment amount in VND (integer)
            order_info: Order description
            return_url: URL to redirect after payment
            notify_url: IPN callback URL
            
        Returns:
            dict with 'success', 'pay_url', 'request_id', 'error'
        """
        config = MoMoService.get_config()
        request_id = str(uuid.uuid4())
        
        # Build URLs
        if return_url is None:
            return_url = url_for('site.momo_return', _external=True)
        if notify_url is None:
            notify_url = url_for('site.momo_ipn', _external=True)
        
        request_type = "captureWallet"
        extra_data = ""
        
        # Build raw signature (MUST be in alphabetical order)
        raw_signature = (
            f"accessKey={config['access_key']}"
            f"&amount={amount}"
            f"&extraData={extra_data}"
            f"&ipnUrl={notify_url}"
            f"&orderId={order_id}"
            f"&orderInfo={order_info}"
            f"&partnerCode={config['partner_code']}"
            f"&redirectUrl={return_url}"
            f"&requestId={request_id}"
            f"&requestType={request_type}"
        )
        
        signature = MoMoService.generate_signature(raw_signature, config['secret_key'])
        
        request_body = {
            "partnerCode": config['partner_code'],
            "accessKey": config['access_key'],
            "requestId": request_id,
            "amount": str(amount),
            "orderId": order_id,
            "orderInfo": order_info,
            "redirectUrl": return_url,
            "ipnUrl": notify_url,
            "extraData": extra_data,
            "requestType": request_type,
            "signature": signature,
            "lang": "vi"
        }
        
        try:
            response = requests.post(
                config['endpoint'],
                json=request_body,
                headers={'Content-Type': 'application/json'},
                timeout=30
            )
            result = response.json()
            
            if result.get('resultCode') == 0:
                return {
                    'success': True,
                    'pay_url': result.get('payUrl'),
                    'qr_code_url': result.get('qrCodeUrl'),
                    'request_id': request_id,
                    'error': None
                }
            else:
                return {
                    'success': False,
                    'pay_url': None,
                    'request_id': request_id,
                    'error': result.get('message', 'Unknown error'),
                    'result_code': result.get('resultCode')
                }
                
        except requests.RequestException as e:
            return {
                'success': False,
                'pay_url': None,
                'request_id': request_id,
                'error': str(e)
            }
    
    @staticmethod
    def verify_ipn_signature(data: dict) -> bool:
        """Verify IPN callback signature from MoMo"""
        config = MoMoService.get_config()
        received_signature = data.get('signature', '')
        
        # Build raw signature from IPN data (alphabetical order)
        raw_signature = (
            f"accessKey={config['access_key']}"
            f"&amount={data.get('amount', '')}"
            f"&extraData={data.get('extraData', '')}"
            f"&message={data.get('message', '')}"
            f"&orderId={data.get('orderId', '')}"
            f"&orderInfo={data.get('orderInfo', '')}"
            f"&orderType={data.get('orderType', '')}"
            f"&partnerCode={data.get('partnerCode', '')}"
            f"&payType={data.get('payType', '')}"
            f"&requestId={data.get('requestId', '')}"
            f"&responseTime={data.get('responseTime', '')}"
            f"&resultCode={data.get('resultCode', '')}"
            f"&transId={data.get('transId', '')}"
        )
        
        expected_signature = MoMoService.generate_signature(raw_signature, config['secret_key'])
        return hmac.compare_digest(received_signature, expected_signature)
    
    @staticmethod
    def is_payment_successful(result_code) -> bool:
        """Check if payment was successful (code 0)"""
        return int(result_code) == 0

    @staticmethod
    def query_transaction_status(order_id: str, request_id: str) -> dict:
        """Query MoMo for transaction status (server-side verification).

        This is useful as a fallback when IPN cannot reach the server.
        """
        config = MoMoService.get_config()

        if not config.get('query_endpoint'):
            return {
                'success': False,
                'error': 'Missing MOMO_QUERY_ENDPOINT',
            }

        if not order_id or not request_id:
            return {
                'success': False,
                'error': 'Missing order_id or request_id',
            }

        raw_signature = (
            f"accessKey={config['access_key']}"
            f"&orderId={order_id}"
            f"&partnerCode={config['partner_code']}"
            f"&requestId={request_id}"
        )

        signature = MoMoService.generate_signature(raw_signature, config['secret_key'])

        request_body = {
            'partnerCode': config['partner_code'],
            'accessKey': config['access_key'],
            'requestId': request_id,
            'orderId': order_id,
            'signature': signature,
            'lang': 'vi',
        }

        try:
            response = requests.post(
                config['query_endpoint'],
                json=request_body,
                headers={'Content-Type': 'application/json'},
                timeout=30,
            )
            result = response.json()
            return {
                'success': True,
                'result_code': result.get('resultCode'),
                'message': result.get('message'),
                'trans_id': result.get('transId'),
                'raw': result,
            }
        except requests.RequestException as e:
            return {
                'success': False,
                'error': str(e),
            }


# Global instance
momo_service = MoMoService()
