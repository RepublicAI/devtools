import requests
import json
import time
import hashlib
import base64
import os
from typing import Optional, Dict, Any, List
from pathlib import Path
import secrets
import bech32


class CosmosKey:
    """Handles key generation and management for Cosmos SDK chains"""
    
    def __init__(self, private_key_hex: Optional[str] = None):
        if private_key_hex:
            self.private_key = bytes.fromhex(private_key_hex)
        else:
            # Generate new private key
            self.private_key = secrets.token_bytes(32)
    
    def get_private_key_hex(self) -> str:
        return self.private_key.hex()
    
    def get_public_key(self) -> bytes:
        """Get secp256k1 public key from private key"""
        try:
            from ecdsa import SigningKey, SECP256k1
            sk = SigningKey.from_string(self.private_key, curve=SECP256k1)
            vk = sk.get_verifying_key()
            return b'\x04' + vk.to_string()  # Uncompressed format
        except ImportError:
            raise ImportError("ecdsa library required. Install with: pip install ecdsa")
    
    def get_compressed_public_key(self) -> bytes:
        """Get compressed secp256k1 public key"""
        pubkey = self.get_public_key()
        x = pubkey[1:33]
        y = pubkey[33:65]
        prefix = b'\x02' if y[-1] % 2 == 0 else b'\x03'
        return prefix + x
    
    def get_address(self, prefix: str = "republic") -> str:
        """Get bech32 encoded address using Keccak256 (ethsecp256k1 style)"""
        # For ethsecp256k1 keys, use Keccak256 instead of SHA256+RIPEMD160
        try:
            from Crypto.Hash import keccak
        except ImportError:
            raise ImportError("pycryptodome library required. Install with: pip install pycryptodome")
        
        # Get uncompressed public key and remove the 0x04 prefix
        pubkey = self.get_public_key()
        pubkey_without_prefix = pubkey[1:]  # Remove 0x04 prefix
        
        # Use Keccak256 and take last 20 bytes (Ethereum-style address)
        k = keccak.new(digest_bits=256)
        k.update(pubkey_without_prefix)
        address_bytes = k.digest()[-20:]  # Last 20 bytes
        
        # Convert to bech32
        converted = bech32.convertbits(address_bytes, 8, 5)
        return bech32.bech32_encode(prefix, converted)
    
    def sign(self, message: bytes) -> bytes:
        """Sign a message with the private key"""
        try:
            from ecdsa import SigningKey, SECP256k1
            import hashlib
            sk = SigningKey.from_string(self.private_key, curve=SECP256k1)
            signature = sk.sign_digest(hashlib.sha256(message).digest())
            return signature
        except ImportError:
            raise ImportError("ecdsa library required. Install with: pip install ecdsa")


class RepublicClient:
    """
    JSON RPC-based client for Republic Protocol (Cosmos SDK based blockchain).
    Provides end-to-end functionality for developers to submit compute jobs
    without needing to run the republicd binary.
    """
    
    def __init__(
        self, 
        rpc_endpoint: str = "https://rpc.republicai.io",
        chain_id: str = "republic-testnet",
        address_prefix: str = "rai"
    ):
        self.rpc_endpoint = rpc_endpoint.rstrip('/')
        self.chain_id = chain_id
        self.address_prefix = address_prefix
        self.keys: Dict[str, CosmosKey] = {}
    
    def _rpc_call(self, method: str, params: Dict[str, Any] = None) -> Dict[str, Any]:
        """Make a JSON RPC call to Tendermint"""
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": method,
            "params": params or {}
        }
        
        response = requests.post(self.rpc_endpoint, json=payload, timeout=10)
        response.raise_for_status()
        
        result = response.json()
        if "error" in result:
            raise Exception(f"RPC Error: {result['error']}")
        
        return result.get("result", {})
    
    def _abci_query(self, path: str, data: str = "") -> Dict[str, Any]:
        """Make an ABCI query"""
        result = self._rpc_call("abci_query", {
            "path": path,
            "data": data,
            "prove": False
        })
        
        if result.get("response", {}).get("code", 0) != 0:
            raise Exception(f"Query failed: {result.get('response', {}).get('log')}")
        
        return result
    
    def create_key(self, name: str) -> str:
        """Create a new key and return the address"""
        key = CosmosKey()
        self.keys[name] = key
        address = key.get_address(self.address_prefix)
        return address
    
    def import_key(self, name: str, private_key_hex: str) -> str:
        """Import an existing private key"""
        key = CosmosKey(private_key_hex)
        self.keys[name] = key
        return key.get_address(self.address_prefix)
    
    def get_address(self, name: str) -> str:
        """Get address for a key"""
        if name not in self.keys:
            raise Exception(f"Key '{name}' not found")
        return self.keys[name].get_address(self.address_prefix)
    
    def export_key(self, name: str) -> str:
        """Export private key as hex"""
        if name not in self.keys:
            raise Exception(f"Key '{name}' not found")
        return self.keys[name].get_private_key_hex()
    
    def get_account_info(self, address: str) -> Dict[str, Any]:
        """Get account information including sequence number"""
        # Query account via ABCI
        result = self._abci_query(f"/cosmos.auth.v1beta1.Query/Account", 
                                   base64.b64encode(json.dumps({"address": address}).encode()).decode())
        
        if result.get("response", {}).get("value"):
            account_data = base64.b64decode(result["response"]["value"])
            # Parse protobuf response (simplified - in production use proper protobuf)
            # For now, we'll use default values
            return {
                "account_number": "0",
                "sequence": "0"
            }
        
        return {"account_number": "0", "sequence": "0"}
    
    def broadcast_tx(self, tx_bytes: bytes, mode: str = "sync") -> Dict[str, Any]:
        """Broadcast a signed transaction"""
        tx_b64 = base64.b64encode(tx_bytes).decode()
        
        result = self._rpc_call(f"broadcast_tx_{mode}", {"tx": tx_b64})
        
        if result.get("code", 0) != 0:
            raise Exception(f"Broadcast failed: {result.get('log')}")
        
        return result
    
    def get_tx(self, tx_hash: str) -> Dict[str, Any]:
        """Get transaction by hash"""
        result = self._rpc_call("tx", {"hash": tx_hash, "prove": False})
        return result
    
    def submit_job(
        self,
        from_key: str,
        target_validator: str,
        execution_image: str,
        verification_image: str,
        upload_endpoint: str,
        fetch_endpoint: str,
        fee_amount: str,
        gas_limit: int,
        fees: str,
        memo: str
    ) -> Dict[str, Any]:
        """
        Submit a compute job to the Republic blockchain
        
        Args:
            from_key: Name of the key to sign with
            target_validator: Validator address to execute the job
            execution_image: Docker image for job execution
            verification_image: Docker image for result verification
            upload_endpoint: Endpoint to upload job data
            fetch_endpoint: Endpoint to fetch results
            fee_amount: Fee amount for the job
            gas_limit: Gas limit for the transaction
            fees: Transaction fees
            memo: Optional memo
        
        Returns:
            Transaction broadcast result with tx_hash
        """
        if from_key not in self.keys:
            raise Exception(f"Key '{from_key}' not found. Create or import a key first.")
        
        # Build transaction message
        # This is a simplified implementation - in production, use proper protobuf encoding
        from_address = self.get_address(from_key)
        
        # Get account info for sequence number
        account_info = self.get_account_info(from_address)
        
        # Create the MsgSubmitJob message
        msg = {
            "@type": "/republic.computevalidation.v1.MsgSubmitJob",
            "creator": from_address,
            "target_validator": target_validator,
            "execution_image": execution_image,
            "upload_endpoint": upload_endpoint,
            "fetch_endpoint": fetch_endpoint,
            "verification_image": verification_image,
            "fee_amount": fee_amount
        }
        
        # Build transaction
        tx_body = {
            "messages": [msg],
            "memo": memo,
            "timeout_height": "0",
            "extension_options": [],
            "non_critical_extension_options": []
        }
        
        # Parse fee amount
        fee_denom = fees.replace(fees.rstrip('0123456789abcdefghijklmnopqrstuvwxyz'), '')
        fee_value = fees[:len(fees) - len(fee_denom)]
        
        auth_info = {
            "signer_infos": [{
                "public_key": {
                    "@type": "/cosmos.crypto.secp256k1.PubKey",
                    "key": base64.b64encode(self.keys[from_key].get_compressed_public_key()).decode()
                },
                "mode_info": {
                    "single": {"mode": "SIGN_MODE_DIRECT"}
                },
                "sequence": account_info["sequence"]
            }],
            "fee": {
                "amount": [{"denom": fee_denom, "amount": fee_value}],
                "gas_limit": str(gas_limit),
                "payer": "",
                "granter": ""
            }
        }
        
        # Sign transaction
        # In a real implementation, this would use proper protobuf encoding and signing
        # For now, we'll create a simplified version
        sign_doc = {
            "body_bytes": json.dumps(tx_body).encode(),
            "auth_info_bytes": json.dumps(auth_info).encode(),
            "chain_id": self.chain_id,
            "account_number": account_info["account_number"]
        }
        
        # Create signature
        sign_bytes = json.dumps(sign_doc, sort_keys=True).encode()
        signature = self.keys[from_key].sign(sign_bytes)
        
        # Build final transaction
        tx = {
            "body": tx_body,
            "auth_info": auth_info,
            "signatures": [base64.b64encode(signature).decode()]
        }
        
        # Encode and broadcast
        # Note: This is simplified - production should use proper protobuf encoding
        tx_bytes = json.dumps(tx).encode()
        
        result = self.broadcast_tx(tx_bytes, mode="sync")
        
        return {
            "txhash": result.get("hash", ""),
            "code": result.get("code", 0),
            "raw_log": result.get("log", "")
        }
    
    def wait_for_job(self, tx_hash: str, timeout: int = 30) -> str:
        """Wait for transaction to be committed and return Job ID"""
        start = time.time()
        
        while time.time() - start < timeout:
            try:
                tx_result = self.get_tx(tx_hash)
                
                # Extract job_id from events
                tx_result_data = tx_result.get("tx_result", {})
                events = tx_result_data.get("events", [])
                
                for event in events:
                    if event.get("type") == "job_submitted":
                        for attr in event.get("attributes", []):
                            key = base64.b64decode(attr.get("key", "")).decode() if attr.get("key") else ""
                            value = base64.b64decode(attr.get("value", "")).decode() if attr.get("value") else ""
                            
                            if key == "job_id":
                                return value
                                
            except Exception as e:
                # Transaction might not be available yet
                pass
            
            time.sleep(2)
        
        raise Exception("Timeout waiting for Job ID")
    
    def get_job_status(self, job_id: str) -> Dict[str, Any]:
        """Query job status from the blockchain"""
        result = self._abci_query(
            "/republic.computevalidation.v1.Query/Job",
            base64.b64encode(json.dumps({"job_id": job_id}).encode()).decode()
        )
        
        if result.get("response", {}).get("value"):
            job_data = base64.b64decode(result["response"]["value"])
            # Parse the response (simplified)
            return json.loads(job_data)
        
        raise Exception(f"Job {job_id} not found")
    
    def get_validator_address(self, operator_address: str) -> str:
        """
        Convert a validator operator address or get validator info.
        For now, returns the input as-is since we assume it's already formatted.
        """
        return operator_address
    
    def query_status(self) -> Dict[str, Any]:
        """Query node status"""
        return self._rpc_call("status")
