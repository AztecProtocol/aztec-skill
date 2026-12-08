// B26: groth16-verifier v0.1.0 inside Aztec private functions, to compare with the README's vanilla-Noir
// circuit sizes (188,966 fixed key with 1 public input; 438,862 runtime key with 1 public input).
// key1.nr is copied unchanged from v0.1.0 tests/fixed_multiplier_vector/src/key1.nr (the Circom multiplier
// test key: TEST ONLY, it authorises nothing). The function bodies are the README's two usage examples;
// the runtime key's hash is returned, and an app would check it against a trusted hash.
// A parameter may not be called `inputs`: the private macro adds its own `inputs: PrivateContextInputs`
// ("duplicate definitions of inputs found"), so the public inputs are `pub_inputs` here.
mod key1;
use aztec::macros::aztec;

#[aztec]
pub contract B26Groth16 {
    use aztec::macros::functions::external;
    use crate::key1::Key1;
    use runtime_verifier::{Accumulators, BlockResiduals, Hints, Quotient, RawResidue, RawVerificationKey};

    #[external("private")]
    fn verify_fixed(
        pub_inputs: [Field; 1],
        raw: [[u128; 3]; 10],
        residue: [[u128; 3]; 36],
        components: [[Field; 2]; 1],
        accumulators: [[[u128; 3]; 12]; 66],
        quotient: [[u128; 3]; 76],
        block_residuals: [[u128; 3]; 9],
    ) {
        groth16::verify::<Key1, 1>(pub_inputs, raw, residue, components, accumulators, quotient, block_residuals);
    }

    #[external("private")]
    fn verify_runtime(
        alpha: [[u128; 3]; 2],
        beta: [[u128; 3]; 4],
        gamma: [[u128; 3]; 4],
        delta: [[u128; 3]; 4],
        ic: [[[u128; 3]; 2]; 2],
        pub_inputs: [Field; 1],
        proof: [[u128; 3]; 8],
        claimed_l: [[u128; 3]; 2],
        magnitudes: [[Field; 2]; 1],
        negative: [[bool; 2]; 1],
        residue: RawResidue,
        accumulators: Accumulators,
        quotient: Quotient,
        block_residuals: BlockResiduals,
    ) -> Field {
        let key = RawVerificationKey { alpha, beta, gamma, delta, ic };
        let hints = Hints { claimed_l, magnitudes, negative, residue, accumulators, quotient, block_residuals };
        runtime_verifier::verify(key, pub_inputs, proof, hints)
    }
}
