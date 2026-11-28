"""Deploy the $LARPIV test token to Base Sepolia (TESTNET ONLY: the tokens have no value).

    python scripts/deploy_token.py --new-key     # 1. create a fresh minter wallet, saved to .env
                                                 #    -> fund the printed address with free
                                                 #       Base Sepolia ETH from a faucet
    python scripts/deploy_token.py --status      # 2. check the minter's balance
    python scripts/deploy_token.py --deploy      # 3. compile + deploy, saves LARPIV_TOKEN_ADDRESS to .env
    python scripts/deploy_token.py --mint 0xADDR 10   # optional: test-mint to an address

Never put a personal/real wallet key here: --new-key creates a throwaway one.
Dev-only dependencies: web3, py-solc-x (the server itself only needs web3).
"""

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
ENV = ROOT / ".env"

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ENV)

from app import chain  # noqa: E402  (reuses the testnet guardrail + RPC config)


def set_env(key: str, value: str) -> None:
    lines = ENV.read_text(encoding="utf-8").splitlines() if ENV.exists() else []
    lines = [ln for ln in lines if not ln.startswith(f"{key}=")]
    lines.append(f"{key}={value}")
    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.environ[key] = value


def compile_contract():
    import solcx
    version = "0.8.24"
    if version not in [str(v) for v in solcx.get_installed_solc_versions()]:
        solcx.install_solc(version)
    src = (ROOT / "contracts" / "LarpivToken.sol").read_text(encoding="utf-8")
    out = solcx.compile_source(src, output_values=["abi", "bin"], solc_version=version, optimize=True)
    return next(v for k, v in out.items() if k.endswith(":LarpivToken"))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--new-key", action="store_true")
    g.add_argument("--status", action="store_true")
    g.add_argument("--deploy", action="store_true")
    g.add_argument("--mint", nargs=2, metavar=("ADDRESS", "AMOUNT"))
    args = ap.parse_args()

    if args.new_key:
        from eth_account import Account
        if os.getenv("TESTNET_MINTER_KEY"):
            sys.exit("TESTNET_MINTER_KEY already exists in .env; refusing to overwrite it.")
        acct = Account.create()
        set_env("TESTNET_MINTER_KEY", acct.key.hex())
        print("New TESTNET minter wallet saved to .env (key not shown).")
        print(f"Address to fund with free Base Sepolia ETH: {acct.address}")
        return

    w3 = chain.web3()  # raises unless the RPC really is Base Sepolia (chain id 84532)
    acct = chain.minter_account()
    if args.status:
        bal = w3.eth.get_balance(acct.address)
        print(f"Minter {acct.address}: {w3.from_wei(bal, 'ether')} ETH on Base Sepolia")
        if os.getenv("LARPIV_TOKEN_ADDRESS"):
            print("Token:", os.environ["LARPIV_TOKEN_ADDRESS"], "| totalSupply:", chain.token().functions.totalSupply().call())
        return

    if args.deploy:
        if os.getenv("LARPIV_TOKEN_ADDRESS"):
            sys.exit(f"Already deployed at {os.environ['LARPIV_TOKEN_ADDRESS']} (remove it from .env to redeploy).")
        if w3.eth.get_balance(acct.address) == 0:
            sys.exit(f"Minter {acct.address} has no Base Sepolia ETH yet. Fund it from a faucet first.")
        art = compile_contract()
        Contract = w3.eth.contract(abi=art["abi"], bytecode=art["bin"])
        tx = Contract.constructor().build_transaction({
            "from": acct.address, "nonce": w3.eth.get_transaction_count(acct.address), "chainId": chain.CHAIN_ID})
        signed = acct.sign_transaction(tx)
        h = w3.eth.send_raw_transaction(signed.raw_transaction)
        print("Deploying… tx", chain.explorer_tx(h.hex()))
        receipt = w3.eth.wait_for_transaction_receipt(h, timeout=180)
        address = receipt.contractAddress
        set_env("LARPIV_TOKEN_ADDRESS", address)
        tok = w3.eth.contract(address=address, abi=art["abi"])
        print(f"Deployed {tok.functions.name().call()} ({tok.functions.symbol().call()}) at {address}")
        print("Explorer:", chain.explorer_address(address))
        (ROOT / "contracts" / "LarpivToken.abi.json").write_text(__import__("json").dumps(art["abi"], indent=1))
        return

    if args.mint:
        to, amount = args.mint
        tx_hash = chain.mint(to, int(amount))
        print("Minted; tx:", chain.explorer_tx(tx_hash))


if __name__ == "__main__":
    main()
