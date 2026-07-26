import hmac
import hashlib
import time
import base64
import json
from urllib.parse import quote
from app.config import settings
from typing import Dict, Optional

class StreamSigner:
    """HMAC SHA256 URL signing for temporary stream access tokens"""
    
    def __init__(self):
        self.secret = settings.secret_key.encode('utf-8')
        self.ttl = settings.signature_ttl
    
    def generate_signature(self, stream_id: int, timestamp: Optional[int] = None) -> Dict[str, str]:
        """Generate a signed token for stream access"""
        if timestamp is None:
            timestamp = int(time.time())
        
        data = f"{stream_id}:{timestamp}"
        signature = hmac.new(
            self.secret,
            data.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        
        return {
            "signature": signature,
            "timestamp": timestamp,
            "stream_id": stream_id
        }
    
    def verify_signature(self, stream_id: int, timestamp: int, signature: str) -> bool:
        """Verify stream access signature and check expiration"""
        # Check expiration
        current_time = int(time.time())
        if current_time - timestamp > self.ttl:
            return False
        
        # Regenerate and compare
        expected = self.generate_signature(stream_id, timestamp)
        return hmac.compare_digest(expected["signature"], signature)
    
    def create_signed_url(self, stream_id: int, base_url: str) -> str:
        """Create a complete signed URL for stream access"""
        sig = self.generate_signature(stream_id)
        token = base64.b64encode(json.dumps(sig).encode()).decode()
        return f"{base_url}?token={quote(token)}"
    
    def decode_token(self, token: str) -> Optional[Dict]:
        """Decode and verify a signed token from URL parameter"""
        try:
            decoded = base64.b64decode(token.encode())
            data = json.loads(decoded)
            
            if not self.verify_signature(
                data["stream_id"],
                data["timestamp"],
                data["signature"]
            ):
                return None
            return data
        except Exception:
            return None

# Singleton
stream_signer = StreamSigner()
