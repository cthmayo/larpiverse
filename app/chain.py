"""$LARPIV testnet token: minting in-app coins to players' wallets on Base Sepolia.

TESTNET ONLY. Every entry point goes through web3(), which refuses to work unless the RPC
reports chain id 84532 (Base Sepolia), so a misconfigured RPC URL can never mint on a mainnet.
Real-money crypto was deliberately not used (UK crypto promotion/custody rules, bot farming,
hot keys); see CLAUDE.md "Coins".

Env: TESTNET_MINTER_KEY (throwaway key, see scripts/deploy_token.py --new-key),
     LARPIV_TOKEN_ADDRESS, BASE_SEPOLIA_RPC (default https://sepolia.base.org).
"""

import os

CHAIN_ID = 84532  # Base Sepolia
DEFAULT_RPC = "https://sepolia.base.org"
EXPLORER = "https://sepolia.basescan.org"

# Only the functions we use (keeps the runtime free of build artefacts).
TOKEN_ABI = [
    {"type": "function", "name": "mint", "stateMutability": "nonpayable",
     "inputs": [{"name": "to", "type": "address"}, {"name": "amount", "type": "uint256"}], "outputs": []},
    {"type": "function", "name": "balanceOf", "stateMutability": "view",
     "inputs": [{"name": "", "type": "address"}], "outputs": [{"name": "", "type": "uint256"}]},
    {"type": "function", "name": "totalSupply", "stateMutability": "view", "inputs": [], "outputs": [{"name": "", "type": "uint256"}]},
    {"type": "function", "name": "name", "stateMutability": "view", "inputs": [], "outputs": [{"name": "", "type": "string"}]},
    {"type": "function", "name": "symbol", "stateMutability": "view", "inputs": [], "outputs": [{"name": "", "type": "string"}]},
]


class ChainError(Exception):
    pass


def configured() -> bool:
    return bool(os.getenv("TESTNET_MINTER_KEY") and os.getenv("LARPIV_TOKEN_ADDRESS"))


def is_address(value: str) -> bool:
    from web3 import Web3
    return isinstance(value, str) and Web3.is_address(value.strip())


def checksum(value: str) -> str:
    from web3 import Web3
    return Web3.to_checksum_address(value.strip())


def web3():
    """A Web3 connection that is GUARANTEED to be Base Sepolia (or raises)."""
    from web3 import Web3
    w3 = Web3(Web3.HTTPProvider(os.getenv("BASE_SEPOLIA_RPC", DEFAULT_RPC), request_kwargs={"timeout": 8}))
    try:
        cid = w3.eth.chain_id
    except Exception as e:  # noqa: BLE001
        raise ChainError(f"can't reach the testnet RPC: {e}") from e
    if cid != CHAIN_ID:
        raise ChainError(f"refusing to use chain id {cid}: $LARPIV is testnet-only (Base Sepolia {CHAIN_ID})")
    return w3


def minter_account():
    from eth_account import Account
    key = os.getenv("TESTNET_MINTER_KEY")
    if not key:
        raise ChainError("TESTNET_MINTER_KEY is not set")
    return Account.from_key(key)


def token(w3=None):
    w3 = w3 or web3()
    return w3.eth.contract(address=checksum(os.environ["LARPIV_TOKEN_ADDRESS"]), abi=TOKEN_ABI)


def mint(to: str, amount: int) -> str:
    """Send a mint transaction; returns the tx hash immediately (doesn't wait for confirmation)."""
    if amount <= 0:
        raise ChainError("amount must be positive")
    w3 = web3()
    acct = minter_account()
    tx = token(w3).functions.mint(checksum(to), int(amount)).build_transaction({
        "from": acct.address, "nonce": w3.eth.get_transaction_count(acct.address, "pending"), "chainId": CHAIN_ID})
    signed = acct.sign_transaction(tx)
    try:
        h = w3.eth.send_raw_transaction(signed.raw_transaction)
    except Exception as e:  # noqa: BLE001
        raise ChainError(f"mint failed: {e}") from e
    hx = h.hex()
    return hx if hx.startswith("0x") else "0x" + hx


def explorer_tx(tx_hash: str) -> str:
    return f"{EXPLORER}/tx/{tx_hash if tx_hash.startswith('0x') else '0x' + tx_hash}"


def explorer_address(address: str) -> str:
    return f"{EXPLORER}/address/{address}"
