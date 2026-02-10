import click
import json
import sys
import os
from pathlib import Path
from .client import RepublicClient


@click.group()
@click.option('--rpc', default='http://localhost:26657', help='RPC endpoint')
@click.option('--chain-id', default='9001', help='Chain ID')
@click.pass_context
def main(ctx, rpc, chain_id):
    """Republic Protocol Development Tools
    
    End-to-end developer toolkit for submitting compute jobs to Republic blockchain.
    Supports key management, transaction signing, and job submission via JSON RPC.
    """
    ctx.ensure_object(dict)
    ctx.obj['client'] = RepublicClient(rpc_endpoint=rpc, chain_id=chain_id)
    ctx.obj['keyfile'] = Path.home() / '.republic-devtools' / 'keys.json'
    
    # Load saved keys
    if ctx.obj['keyfile'].exists():
        try:
            with open(ctx.obj['keyfile'], 'r') as f:
                keys_data = json.load(f)
                for name, private_key_hex in keys_data.items():
                    ctx.obj['client'].import_key(name, private_key_hex)
        except Exception as e:
            pass


def save_keys(ctx):
    """Save keys to disk"""
    ctx.obj['keyfile'].parent.mkdir(parents=True, exist_ok=True)
    keys_data = {}
    for name in ctx.obj['client'].keys:
        keys_data[name] = ctx.obj['client'].export_key(name)
    
    with open(ctx.obj['keyfile'], 'w') as f:
        json.dump(keys_data, f, indent=2)
    
    # Set restrictive permissions
    try:
        os.chmod(ctx.obj['keyfile'], 0o600)
    except:
        pass


@main.group()
def keys():
    """Key management commands"""
    pass


@keys.command('create')
@click.argument('name')
@click.pass_context
def create_key(ctx, name):
    """Create a new key"""
    try:
        address = ctx.obj['client'].create_key(name)
        save_keys(ctx)
        click.echo(f"✓ Key '{name}' created successfully!")
        click.echo(f"  Address: {address}")
        click.echo(f"\n⚠️  Make sure to fund this address before submitting jobs.")
    except Exception as e:
        click.echo(f"✗ Error: {e}", err=True)
        sys.exit(1)


@keys.command('list')
@click.pass_context
def list_keys(ctx):
    """List all keys"""
    if not ctx.obj['client'].keys:
        click.echo("No keys found. Create one with: republic-dev keys create <name>")
        return
    
    click.echo("Stored keys:")
    for name in ctx.obj['client'].keys:
        address = ctx.obj['client'].get_address(name)
        click.echo(f"  • {name}: {address}")


@keys.command('show')
@click.argument('name')
@click.pass_context
def show_key(ctx, name):
    """Show key details"""
    try:
        address = ctx.obj['client'].get_address(name)
        click.echo(f"Key: {name}")
        click.echo(f"Address: {address}")
    except Exception as e:
        click.echo(f"✗ Error: {e}", err=True)
        sys.exit(1)


@keys.command('export')
@click.argument('name')
@click.pass_context
def export_key(ctx, name):
    """Export private key (use with caution!)"""
    try:
        private_key_hex = ctx.obj['client'].export_key(name)
        click.echo(f"⚠️  WARNING: Keep this private key secure!")
        click.echo(f"Private key for '{name}':")
        click.echo(private_key_hex)
    except Exception as e:
        click.echo(f"✗ Error: {e}", err=True)
        sys.exit(1)


@keys.command('import')
@click.argument('name')
@click.argument('private_key_hex')
@click.pass_context
def import_key_cmd(ctx, name, private_key_hex):
    """Import a private key"""
    try:
        address = ctx.obj['client'].import_key(name, private_key_hex)
        save_keys(ctx)
        click.echo(f"✓ Key '{name}' imported successfully!")
        click.echo(f"  Address: {address}")
    except Exception as e:
        click.echo(f"✗ Error: {e}", err=True)
        sys.exit(1)


@main.command()
@click.option('--from', 'from_key', required=True, help='Key name to sign with')
@click.option('--validator', required=True, help='Target validator operator address')
@click.option('--image', required=True, help='Docker image for job execution')
@click.option('--verification', default='example-verification:latest', help='Docker image for verification')
@click.option('--upload-endpoint', default='http://localhost:8080/upload', help='Upload endpoint')
@click.option('--fetch-endpoint', default='http://localhost:8080/result', help='Fetch endpoint')
@click.option('--fee', default='1000000atest', help='Job fee amount')
@click.option('--gas', default=1000000, help='Gas limit')
@click.option('--fees', default='1000000000000000atest', help='Transaction fees')
@click.option('--wait/--no-wait', default=True, help='Wait for job ID')
@click.pass_context
def submit(ctx, from_key, validator, image, verification, upload_endpoint, fetch_endpoint, fee, gas, fees, wait):
    """Submit a compute job to the Republic blockchain
    
    Example:
        republic-dev submit --from user1 --validator republicvaloper1... --image llama-inference:latest
    """
    client = ctx.obj['client']
    
    try:
        click.echo(f"📤 Submitting job...")
        click.echo(f"  From: {from_key} ({client.get_address(from_key)})")
        click.echo(f"  Validator: {validator}")
        click.echo(f"  Execution image: {image}")
        click.echo(f"  Verification image: {verification}")
        
        resp = client.submit_job(
            from_key=from_key,
            target_validator=validator,
            execution_image=image,
            verification_image=verification,
            upload_endpoint=upload_endpoint,
            fetch_endpoint=fetch_endpoint,
            fee_amount=fee,
            gas_limit=gas,
            fees=fees
        )
        
        click.echo(f"\n✓ Job submitted successfully!")
        click.echo(f"  TX Hash: {resp['txhash']}")
        
        if wait:
            click.echo(f"\n⏳ Waiting for transaction to be committed...")
            job_id = client.wait_for_job(resp['txhash'])
            click.echo(f"✓ Job ID: {job_id}")
            click.echo(f"\nCheck status with: republic-dev status {job_id}")
        
    except Exception as e:
        click.echo(f"\n✗ Error: {e}", err=True)
        sys.exit(1)


@main.command()
@click.argument('job_id')
@click.option('--watch', '-w', is_flag=True, help='Watch for status changes')
@click.option('--interval', default=5, help='Polling interval in seconds (for --watch)')
@click.pass_context
def status(ctx, job_id, watch, interval):
    """Get the status of a job
    
    Example:
        republic-dev status job_123
        republic-dev status job_123 --watch
    """
    client = ctx.obj['client']
    
    try:
        if watch:
            import time
            click.echo(f"👀 Watching job {job_id} (polling every {interval}s, Ctrl+C to stop)...")
            last_status = None
            
            while True:
                try:
                    resp = client.get_job_status(job_id)
                    current_status = resp.get('job', {}).get('status', 'Unknown')
                    
                    if current_status != last_status:
                        click.echo(f"\n[{time.strftime('%H:%M:%S')}] Status: {current_status}")
                        if current_status in ['Succeeded', 'Failed']:
                            click.echo(json.dumps(resp, indent=2))
                            break
                        last_status = current_status
                    else:
                        click.echo('.', nl=False)
                    
                    time.sleep(interval)
                except KeyboardInterrupt:
                    click.echo("\n\nStopped watching.")
                    break
        else:
            resp = client.get_job_status(job_id)
            click.echo(json.dumps(resp, indent=2))
            
    except Exception as e:
        click.echo(f"✗ Error: {e}", err=True)
        sys.exit(1)


@main.command()
@click.pass_context
def node_status(ctx):
    """Check blockchain node status"""
    client = ctx.obj['client']
    
    try:
        click.echo(f"🔍 Checking node at {client.rpc_endpoint}...")
        status = client.query_status()
        
        node_info = status.get('node_info', {})
        sync_info = status.get('sync_info', {})
        
        click.echo(f"\n✓ Node is reachable!")
        click.echo(f"  Network: {node_info.get('network', 'unknown')}")
        click.echo(f"  Version: {node_info.get('version', 'unknown')}")
        click.echo(f"  Latest block: {sync_info.get('latest_block_height', 'unknown')}")
        click.echo(f"  Catching up: {sync_info.get('catching_up', 'unknown')}")
        
    except Exception as e:
        click.echo(f"✗ Cannot connect to node: {e}", err=True)
        click.echo(f"  Make sure the blockchain is running at {client.rpc_endpoint}")
        sys.exit(1)


@main.command()
@click.option('--key', required=True, help='Key name to submit from')
@click.option('--validator', required=True, help='Target validator operator address')
@click.option('--model', default='meta-llama/Llama-2-7b-chat-hf', help='Hugging Face model ID')
@click.option('--prompt', default='What is the meaning of life?', help='Prompt for the LLM')
@click.option('--image', default='republic-llm-inference:latest', help='LLM inference Docker image')
@click.pass_context
def submit_llm(ctx, key, validator, model, prompt, image):
    """Submit an LLM inference job (convenience command)
    
    Example:
        republic-dev submit-llm --key user1 --validator republicvaloper1... --prompt "Hello, world!"
    """
    click.echo(f"🤖 Submitting LLM inference job...")
    click.echo(f"  Model: {model}")
    click.echo(f"  Prompt: {prompt}")
    
    # Note: In production, you'd pass model/prompt via job parameters or environment
    # For now, we use the default image which has these baked in
    
    ctx.invoke(submit, 
               from_key=key, 
               validator=validator, 
               image=image,
               verification='example-verification:latest')


if __name__ == '__main__':
    main(obj={})
