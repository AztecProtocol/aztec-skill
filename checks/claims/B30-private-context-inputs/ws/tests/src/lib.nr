// B30 tests: the library value read through finish() equals the macro's inputs.protocol_nullifier,
// is the same in a nested call, and is non-zero and differs between transactions.
use aztec::test::helpers::test_environment::TestEnvironment;
use inputs_probe::InputsProbe;

#[test]
unconstrained fn library_reads_protocol_nullifier_through_finish() {
    let mut env = TestEnvironment::new();
    let a = env.create_light_account();
    let p = env.deploy("@inputs_probe/InputsProbe").without_initializer();
    let r1 = env.call_private(a, InputsProbe::at(p).both());
    assert(r1[0] != 0, "protocol nullifier is set");
    assert(r1[0] == r1[1], "library value equals inputs.protocol_nullifier");
    let r2 = env.call_private(a, InputsProbe::at(p).both());
    assert(r2[0] == r2[1]);
    assert(r1[0] != r2[0], "differs per transaction");
    let n = env.call_private(a, InputsProbe::at(p).outer_and_nested());
    assert(n[0] == n[1], "same value in the nested call");
}
