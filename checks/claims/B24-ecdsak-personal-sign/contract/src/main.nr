// B24 variant: the stock v6.0.0 EcdsaKAccount with one change in is_valid_impl: it verifies an EIP-191
// personal_sign signature, keccak256("\x19Ethereum Signed Message:\n32" || outer_hash), instead of sha256(outer_hash).
// (The same idea as Galactica-corp/aztec-zkkyc's ecdsa_k_eth_signer_account, written here from the stock contract.)
// Account contract that uses ECDSA signatures for authentication on the same curve as Ethereum.
// The signing key is stored in an immutable private note and should be different from the signing key.
use aztec::macros::aztec;

#[aztec]
pub contract EcdsaKEip191Account {
    use aztec::{
        authwit::{account::AccountActions, entrypoint::app::AppPayload},
        context::PrivateContext,
        macros::{functions::{allow_phase_change, external, initializer, noinitcheck, view}, storage::storage},
        messages::delivery::MessageDelivery,
        oracle::auth_witness::get_auth_witness_as_bytes,
        state_vars::SinglePrivateImmutable,
    };

    use ecdsa_public_key_note::EcdsaPublicKeyNote;

    #[storage]
    struct Storage<Context> {
        signing_public_key: SinglePrivateImmutable<EcdsaPublicKeyNote, Context>,
    }

    // Creates a new account out of an ECDSA public key to use for signature verification
    #[external("private")]
    #[initializer]
    fn constructor(signing_pub_key_x: [u8; 32], signing_pub_key_y: [u8; 32]) {
        let pub_key_note = EcdsaPublicKeyNote { x: signing_pub_key_x, y: signing_pub_key_y };

        // The deployment transaction is typically sent from a separate account (e.g. a fee-paying deployer), which
        // would otherwise be used as the sender for tags. We override it with this account's own address so the
        // recipient can discover the note by registering the account address, regardless of who deployed it.
        self.storage.signing_public_key.initialize(pub_key_note).deliver(MessageDelivery::onchain_unconstrained()
            .with_sender(self.address));
    }

    // @dev: If you globally change the entrypoint signature don't forget to update account_entrypoint.ts file
    // (specifically `getEntrypointAbi()`)
    // using noinitcheck is an optimization, it reduces gates by omitting a check that the contract has been initialized
    #[external("private")]
    #[noinitcheck]
    #[allow_phase_change]
    fn entrypoint(app_payload: AppPayload, fee_payment_method: u8, cancellable: bool) {
        let actions = AccountActions::init(self.context, is_valid_impl);
        actions.entrypoint(app_payload, fee_payment_method, cancellable);
    }

    #[external("private")]
    #[noinitcheck]
    #[view]
    fn verify_private_authwit(inner_hash: Field) -> Field {
        let actions = AccountActions::init(self.context, is_valid_impl);
        actions.verify_private_authwit(inner_hash)
    }

    // docs:start:is_valid_impl
    #[contract_library_method]
    fn is_valid_impl(context: &mut PrivateContext, outer_hash: Field) -> bool {
        // Load public key from storage
        let storage = Storage::init(context);
        let public_key = storage.signing_public_key.get_note();

        // Safety: The witness is only used as a "magical value" that makes the signature verification below pass.
        // Hence it's safe.
        let signature: [u8; 64] = unsafe { get_auth_witness_as_bytes(outer_hash) };

        // EIP-191 personal_sign over the 32 bytes of outer_hash
        let outer_hash_bytes: [u8; 32] = outer_hash.to_be_bytes();
        let tail = "Ethereum Signed Message:\n32".as_bytes(); // 27 bytes after the 0x19 byte
        let mut msg: [u8; 60] = [0; 60];
        msg[0] = 0x19;
        for i in 0..27 {
            msg[1 + i] = tail[i];
        }
        for i in 0..32 {
            msg[28 + i] = outer_hash_bytes[i];
        }
        let hashed_message: [u8; 32] = keccak256::keccak256(msg, 60);
        std::ecdsa_secp256k1::verify_signature(public_key.x, public_key.y, signature, hashed_message)
    }
    // docs:end:is_valid_impl
}
