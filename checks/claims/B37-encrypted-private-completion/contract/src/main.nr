use aztec::macros::aztec;

mod payment {
    use aztec::protocol::{
        address::AztecAddress, hash::poseidon2_hash_with_separator, point::EmbeddedCurvePoint, traits::ToField,
    };

    global PARTIAL: u32 = 0x42333701;
    global VALIDITY: u32 = 0x42333702;
    global PAYMENT_NOTE: u32 = 0x42333705;

    pub fn partial_commitment(owner: AztecAddress, randomness: Field) -> Field {
        poseidon2_hash_with_separator([owner.to_field(), randomness], PARTIAL)
    }

    pub fn request_validity(commitment: Field, payer: AztecAddress, key: EmbeddedCurvePoint) -> Field {
        poseidon2_hash_with_separator([commitment, payer.to_field(), key.x, key.y], VALIDITY)
    }

    pub fn payment_note_hash(commitment: Field, amount: u128, salt: Field) -> Field {
        poseidon2_hash_with_separator([commitment, amount.to_field(), salt], PAYMENT_NOTE)
    }
}

#[aztec]
pub contract EncryptedCompletion {
    use aztec::{
        context::{NoteExistenceRequest, NullifierExistenceRequest},
        keys::{
            ecdh_shared_secret::derive_ecdh_shared_secret, ephemeral::generate_ephemeral_key_pair,
            getters::get_public_keys,
        },
        macros::{functions::{external, initializer}, storage::storage},
        messages::{delivery::MessageDelivery, encryption::poseidon2::poseidon2_encrypt},
        note::utils::compute_note_nullifier,
        oracle::random::random,
        protocol::{
            address::AztecAddress,
            hash::{
                compute_siloed_note_hash, compute_siloed_nullifier, compute_unique_note_hash,
                poseidon2_hash_with_separator,
            },
            point::EmbeddedCurvePoint,
            traits::ToField,
        },
        state_vars::Owned,
    };
    use balance_set::BalanceSet;
    use crate::payment::{partial_commitment, payment_note_hash, request_validity};

    global COMPLETED: u32 = 0x42333703;
    global COMPLETION_TAG: u32 = 0x42333704;

    #[storage]
    struct Storage<Context> {
        balances: Owned<BalanceSet<Context>, Context>,
    }

    #[external("private")]
    #[initializer]
    fn fund(amount: u128) {
        self.storage.balances.at(self.msg_sender()).add(amount).deliver(
            MessageDelivery::onchain_constrained(),
        );
    }

    #[external("utility")]
    unconstrained fn balance(owner: AztecAddress) -> u128 {
        self.storage.balances.at(owner).balance_of()
    }

    #[external("private")]
    fn create_request(payer: AztecAddress, randomness: Field, request_key: EmbeddedCurvePoint) {
        assert(randomness != 0, "zero request randomness");
        assert(!request_key.is_infinite(), "invalid request key");
        let commitment = partial_commitment(self.msg_sender(), randomness);
        let validity = request_validity(commitment, payer, request_key);
        // The contract only writes this domain-separated marker after binding the request to its caller.
        self.context.push_nullifier_unsafe(validity);
    }

    #[external("private")]
    fn complete(commitment: Field, request_key: EmbeddedCurvePoint, amount: u128) {
        assert(amount > 0, "zero payment");
        assert(!request_key.is_infinite(), "invalid request key");
        let payer = self.msg_sender();
        let validity = request_validity(commitment, payer, request_key);
        self.context.assert_nullifier_exists(NullifierExistenceRequest::for_settled(
            compute_siloed_nullifier(self.address, validity),
        ));

        // The protocol rejects a duplicate, even if the payer changes the amount or submits concurrently.
        self.context.push_nullifier_unsafe(poseidon2_hash_with_separator([commitment], COMPLETED));
        self.storage.balances.at(payer).sub(amount).deliver(MessageDelivery::onchain_constrained());

        // Keep the note hash hiding even for an observer who knows the request commitment.
        // Safety: The payer already knows the amount and supplies randomness for its own privacy.
        let salt = unsafe { random() };
        assert(salt != 0, "zero payment salt");
        self.context.push_note_hash(payment_note_hash(commitment, amount, salt));

        let (sender_secret, sender_key) = generate_ephemeral_key_pair();
        assert(!sender_key.is_infinite(), "invalid sender key");
        let shared = derive_ecdh_shared_secret(sender_secret, request_key);
        // Each completion uses a fresh ECDH key. The third plaintext field binds the ciphertext to the request.
        let ciphertext = poseidon2_encrypt([amount.to_field(), salt, commitment], shared, 0);
        let tag = poseidon2_hash_with_separator([commitment], COMPLETION_TAG);
        let payload = [sender_key.x, sender_key.y].concat(ciphertext);
        // This API publishes the payload as supplied. All preimage fields are encrypted above.
        self.context.emit_private_log_unsafe(tag, BoundedVec::from_array(payload));
    }

    #[external("private")]
    fn spend(randomness: Field, amount: u128, salt: Field, note_nonce: Field) {
        let owner = self.msg_sender();
        let commitment = partial_commitment(owner, randomness);
        let siloed_hash = compute_siloed_note_hash(self.address, payment_note_hash(commitment, amount, salt));
        let unique_hash = compute_unique_note_hash(note_nonce, siloed_hash);
        self.context.assert_note_exists(NoteExistenceRequest::for_settled(unique_hash));

        let owner_keys = get_public_keys(owner);
        let nhk_app = self.context.request_nhk_app(owner_keys.npk_m_hash);
        // The second argument is zero for a settled note.
        self.context.push_nullifier_for_note_hash(compute_note_nullifier(unique_hash, [nhk_app]), 0);
        self.storage.balances.at(owner).add(amount).deliver(MessageDelivery::onchain_constrained());
    }
}
