use aztec::protocol::hash::poseidon2_hash;

// N chained poseidon2 hashes: a gate-count dial. The result is returned so nothing is optimised away.
pub fn work<let N: u32>(x: Field) -> Field {
    let mut acc = x;
    for i in 0..N {
        acc = poseidon2_hash([acc, i as Field]);
    }
    acc
}
