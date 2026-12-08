// B3: the token-bucket (GCRA) floor `anchor - interval * (burst - 1)` from skill §5.15 Build.
// Unguarded u64 form, guarded u64 form (0 when the product is larger than the anchor) and a Field form.
// Inputs go through black_box so the arithmetic runs at execution time, not at compile time.
use std::hint::black_box;

fn floor_unguarded(anchor: u64, interval: u64, burst: u64) -> u64 {
    anchor - interval * (burst - 1)
}

fn floor_guarded(anchor: u64, interval: u64, burst: u64) -> u64 {
    let back = interval * (burst - 1);
    if back > anchor { 0 } else { anchor - back }
}

fn floor_field(anchor: Field, interval: Field, burst: Field) -> Field {
    anchor - interval * (burst - 1)
}

// One use: returns the new tat; fails if the bucket is empty.
fn use_once(tat: u64, anchor: u64, interval: u64, burst: u64) -> u64 {
    let f = floor_guarded(anchor, interval, burst);
    let e = if tat > f { tat } else { f };
    assert(anchor >= e, "rate limited");
    e + interval
}

// Product below the anchor: both u64 forms agree.
#[test]
fn product_below_anchor_constrained() {
    let (a, i, b) = (black_box(1_700_000_000), black_box(600), black_box(5));
    assert(floor_unguarded(a, i, b) == 1_700_000_000 - 2400);
    assert(floor_guarded(a, i, b) == 1_700_000_000 - 2400);
}

// Product above the anchor: the unguarded form fails the circuit (constrained run).
#[test(should_fail_with = "attempt to subtract with overflow")]
fn product_above_anchor_unguarded_constrained() {
    let (a, i, b) = (black_box(1000), black_box(600), black_box(3));
    let _ = floor_unguarded(a, i, b);
}

// Same, unconstrained (Brillig) run.
#[test(should_fail_with = "attempt to subtract with overflow")]
unconstrained fn product_above_anchor_unguarded_brillig() {
    let (a, i, b) = (black_box(1000), black_box(600), black_box(3));
    let _ = floor_unguarded(a, i, b);
}

// A realistic case: a one-year interval with a burst of 60 is more than a 2023 timestamp.
#[test(should_fail_with = "attempt to subtract with overflow")]
fn year_interval_large_burst_unguarded_constrained() {
    let (a, i, b) = (black_box(1_700_000_000), black_box(31_536_000), black_box(60));
    let _ = floor_unguarded(a, i, b);
}

// The guarded form returns 0 instead, and a use still works.
#[test]
fn product_above_anchor_guarded_constrained() {
    let (a, i, b) = (black_box(1000), black_box(600), black_box(3));
    assert(floor_guarded(a, i, b) == 0);
    assert(use_once(0, a, i, b) == 600);
}

// The Field form does not fail: it wraps to p - 200, a huge value.
#[test]
fn field_form_wraps_silently() {
    let (a, i, b) = (black_box(1000), black_box(600), black_box(3));
    let e = floor_field(a, i, b);
    assert(e + 200 == 0, "e is -200 mod p");
    assert(!e.lt(1_000_000_000_000), "wrapped value is not small");
}

// The guarded floor gives exactly `burst` uses after a dormant period, then limits.
#[test]
fn burst_after_dormancy_is_exactly_burst() {
    let (i, b) = (black_box(600), black_box(3));
    let anchor = black_box(1_700_000_000);
    let mut tat = 0;
    for _ in 0..3 {
        tat = use_once(tat, anchor, i, b);
    }
    assert(tat == anchor + 600);
}

#[test(should_fail_with = "rate limited")]
fn one_more_than_burst_fails() {
    let (i, b) = (black_box(600), black_box(3));
    let anchor = black_box(1_700_000_000);
    let mut tat = 0;
    for _ in 0..4 {
        tat = use_once(tat, anchor, i, b);
    }
}

// burst = 0 also fails every use (burst - 1 underflows), guarded or not.
#[test(should_fail_with = "attempt to subtract with overflow")]
fn burst_zero_fails_even_guarded() {
    let (a, i, b) = (black_box(1_700_000_000), black_box(600), black_box(0));
    let _ = floor_guarded(a, i, b);
}
