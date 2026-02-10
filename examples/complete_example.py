#!/usr/bin/env python3

import sys
import os
import time
import subprocess
import json
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from republic_devtools.client import RepublicClient


def check_command_exists(command):
    """Check if a command exists"""
    try:
        subprocess.run([command, "--version"], capture_output=True, check=True)
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False


def is_chain_running(rpc_endpoint="http://localhost:26657"):
    """Check if the blockchain is running"""
    import requests
    try:
        response = requests.get(f"{rpc_endpoint}/status", timeout=2)
        return response.status_code == 200
    except:
        return False


def build_docker_image():
    """Build the LLM inference Docker container"""
    print("\n" + "="*60)
    print("Building Docker Container")
    print("="*60)
    
    dockerfile_dir = Path(__file__).parent.parent / "containers" / "llm-inference"
    
    if not dockerfile_dir.exists():
        print(f"✗ Directory not found: {dockerfile_dir}")
        return False
    
    print(f"Building from: {dockerfile_dir}")
    print("This may take a few minutes on first build...")
    
    try:
        result = subprocess.run(
            ["docker", "build", "-t", "republic-llm-inference:latest", "."],
            cwd=str(dockerfile_dir),
            capture_output=True,
            text=True
        )
        
        if result.returncode == 0:
            print("✓ Docker image built successfully: republic-llm-inference:latest")
            return True
        else:
            print(f"✗ Docker build failed:")
            print(result.stderr)
            return False
    except Exception as e:
        print(f"✗ Error building Docker image: {e}")
        return False


def main():
    print("""
╔════════════════════════════════════════════════════════════╗
║   Republic Protocol DevTools - Complete E2E Example        ║
║   LLM Inference Job Submission via JSON RPC                ║
╚════════════════════════════════════════════════════════════╝
""")
    
    # Configuration
    RPC_ENDPOINT = "http://localhost:26657"
    CHAIN_ID = "9001"
    
    # Step 1: Check prerequisites
    print("\n[1/6] Checking prerequisites...")
    
    if not check_command_exists("docker"):
        print("✗ Docker is not installed or not in PATH")
        print("  Please install Docker: https://docs.docker.com/get-docker/")
        sys.exit(1)
    print("  ✓ Docker is available")
    
    # Step 2: Check if chain is running
    print("\n[2/6] Checking blockchain status...")
    
    if not is_chain_running(RPC_ENDPOINT):
        print(f"✗ Blockchain is not running at {RPC_ENDPOINT}")
        print("\n  To start the blockchain, run:")
        print("    bash local_node.sh")
        print("\n  Or if on Windows:")
        print("    bash -c './local_node.sh'")
        print("\n  Wait for the chain to start, then run this script again.")
        sys.exit(1)
    
    print(f"  ✓ Blockchain is running at {RPC_ENDPOINT}")
    
    # Step 3: Build Docker container
    print("\n[3/6] Building Docker container...")
    
    if not build_docker_image():
        print("\n✗ Failed to build Docker image")
        sys.exit(1)
    
    # Step 4: Initialize client and setup keys
    print("\n[4/6] Setting up Republic client and keys...")
    
    client = RepublicClient(rpc_endpoint=RPC_ENDPOINT, chain_id=CHAIN_ID)
    
    # Check node status
    try:
        status = client.query_status()
        print(f"  ✓ Connected to network: {status.get('node_info', {}).get('network', 'unknown')}")
    except Exception as e:
        print(f"  ✗ Failed to connect to node: {e}")
        sys.exit(1)
    
    # Create a test key
    print("\n  Creating test key 'dev-user'...")
    try:
        address = client.create_key("dev-user")
        print(f"  ✓ Key created: {address}")
        print(f"\n  ⚠️  IMPORTANT: This address needs to be funded!")
        print(f"  If you're using local_node.sh, this creates test accounts.")
        print(f"  You may need to either:")
        print(f"    1. Import an existing funded key, or")
        print(f"    2. Transfer funds to this address from a genesis account")
        
        # For demo purposes, let's also show how to import a key
        print(f"\n  💡 TIP: To import an existing key:")
        print(f"     client.import_key('my-key', 'PRIVATE_KEY_HEX')")
        
    except Exception as e:
        print(f"  Note: {e}")
        print(f"  Using existing key if available...")
    
    # For demo: You would typically use an already funded validator
    # This is a placeholder - replace with your actual validator address
    VALIDATOR_ADDRESS = "republicvaloper1..." # Replace with actual validator
    
    print(f"\n  Note: Using placeholder validator address.")
    print(f"  In production, get the real validator address from the chain:")
    print(f"    republicd query staking validators")
    
    # Step 5: Submit job
    print("\n[5/6] Submitting LLM inference job...")
    print(f"  Model: gpt2")
    print(f"  Prompt: What is the future of decentralized AI?")
    
    # NOTE: This will likely fail if the key isn't funded
    # This is expected behavior - the example shows the complete flow
    
    print("\n  ⚠️  This step requires:")
    print("    1. A funded account")
    print("    2. A running validator")
    print("    3. A file server for job results")
    print("\n  For a complete working example, please:")
    print("    1. Start the chain with: bash local_node.sh")
    print("    2. Run the full E2E test: bash x/computevalidation/test_data/full_e2e_test.sh")
    print("    3. Use the validator and key from that test")
    
    # Uncomment below to actually submit (requires setup from full_e2e_test.sh)
    """
    try:
        resp = client.submit_job(
            from_key="dev-user",
            target_validator=VALIDATOR_ADDRESS,
            execution_image="republic-llm-inference:latest",
            verification_image="example-verification:latest",
            upload_endpoint="http://localhost:8080/upload",
            fetch_endpoint="http://localhost:8080/result",
        )
        
        print(f"\n  ✓ Job submitted!")
        print(f"    TX Hash: {resp['txhash']}")
        
        # Step 6: Monitor job
        print("\n[6/6] Waiting for job ID...")
        job_id = client.wait_for_job(resp['txhash'])
        print(f"  ✓ Job ID: {job_id}")
        
        print(f"\n  Monitoring job status...")
        for i in range(30):
            status_resp = client.get_job_status(job_id)
            status = status_resp.get('job', {}).get('status', 'Unknown')
            print(f"    [{i+1}/30] Status: {status}")
            
            if status in ['Succeeded', 'Failed']:
                print(f"\n  Job completed!")
                print(json.dumps(status_resp, indent=2))
                break
            
            time.sleep(5)
        
    except Exception as e:
        print(f"\n  Expected error (setup incomplete): {e}")
    """
    
    print("\n" + "="*60)
    print("Example Summary")
    print("="*60)
    print("\n✓ Prerequisites checked")
    print("✓ Blockchain connectivity verified")
    print("✓ Docker image built: republic-llm-inference:latest")
    print("✓ Client initialized with JSON RPC")
    
    print("\n📚 Next Steps:")
    print("  1. Complete the full chain setup using:")
    print("     bash x/computevalidation/test_data/full_e2e_test.sh")
    print("\n  2. Or manually:")
    print("     - Fund the dev-user account")
    print("     - Get a validator address")
    print("     - Start the file server")
    print("     - Uncomment the job submission code above")
    
    print("\n  3. Use the CLI tool:")
    print("     pip install -e .")
    print("     republic-dev keys list")
    print("     republic-dev node-status")
    print("     republic-dev submit --from dev-user --validator <addr> --image republic-llm-inference:latest")
    
    print("\n" + "="*60)
    print("Example complete! 🎉")
    print("="*60 + "\n")


if __name__ == "__main__":
    main()
