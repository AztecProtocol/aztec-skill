// B17 stand-in for aztec-standards' Vault (v6.0.0), whose class is too large to publish on a default
// local network (64,160 DA gas against the 55,836 the node admits per transaction). It keeps exactly
// the Vault's deployment and linking surface: the public constructor (asset, offset) with the
// deployer-must-be-non-zero check, the deployer-only one-time set_shares_token, and the shares() view.
use aztec::macros::aztec;

#[aztec]
pub contract VaultLinkStub {
    use aztec::{
        macros::{functions::{external, initializer, view}, storage::storage},
        oracle::get_contract_instance::get_contract_instance_deployer_avm,
        protocol::address::AztecAddress,
        state_vars::PublicImmutable,
    };

    #[storage]
    struct Storage<Context> {
        asset: PublicImmutable<AztecAddress, Context>,
        shares: PublicImmutable<AztecAddress, Context>,
        vault_offset: PublicImmutable<u128, Context>,
    }

    #[external("public")]
    #[initializer]
    fn constructor(asset: AztecAddress, vault_offset: u128) {
        assert(!asset.is_zero(), "asset must not be zero");
        assert(vault_offset > 0, "vault_offset must be greater than 0");
        let deployer = get_contract_instance_deployer_avm(self.address).unwrap();
        assert(!deployer.is_zero(), "universal deploy not supported");
        self.storage.asset.initialize(asset);
        self.storage.vault_offset.initialize(vault_offset);
    }

    #[external("public")]
    fn set_shares_token(shares: AztecAddress) {
        let deployer = get_contract_instance_deployer_avm(self.address).unwrap();
        assert(self.msg_sender().eq(deployer), "caller is not deployer");
        self.storage.shares.initialize(shares);
    }

    #[external("public")]
    #[view]
    fn shares() -> AztecAddress {
        self.storage.shares.read()
    }
}
