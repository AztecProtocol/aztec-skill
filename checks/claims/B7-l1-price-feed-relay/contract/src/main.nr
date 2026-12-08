// B7: an L2 price oracle fed by an L1 portal through L1-to-L2 messages.
// The portal (l1/src/PriceRelay.sol) reads a mock L1 feed and sends
// content = sha256_to_field(selector("price(uint256,uint256)") || price || updated_at).
// Anyone may relay: the message secret is the public constant [0], so whoever holds the leaf index
// can call update_price. The message hash binds the sender (the portal address stored here), so
// only messages the portal sent can be consumed. A monotonic updated_at check stops an older,
// still unconsumed message from overwriting a newer price.
use aztec::protocol::hash::sha256_to_field;
use aztec::macros::aztec;

// Must match PriceRelay.sol: sha256ToField(abi.encodeWithSignature("price(uint256,uint256)", price, updatedAt)).
pub fn content_hash(price: u128, updated_at: u64) -> Field {
    let selector = comptime { keccak256::keccak256("price(uint256,uint256)".as_bytes(), 22) };
    let price_bytes: [u8; 32] = (price as Field).to_be_bytes();
    let time_bytes: [u8; 32] = (updated_at as Field).to_be_bytes();
    let mut b = [0; 68];
    for i in 0..4 {
        b[i] = selector[i];
    }
    for i in 0..32 {
        b[i + 4] = price_bytes[i];
        b[i + 36] = time_bytes[i];
    }
    sha256_to_field(b)
}


#[aztec]
pub contract PriceOracle {
    use aztec::{
        macros::{functions::{external, initializer, view}, storage::storage},
        protocol::address::EthAddress,
        state_vars::{DelayedPublicMutable, PublicImmutable, PublicMutable},
    };

    // The v6.0.0 minimum (DELAYED_PUBLIC_MUTABLE_MINIMUM_DELAY): a shorter delay fails to compile.
    global PRICE_DELAY_S: u64 = 3600;

    #[storage]
    struct Storage<Context> {
        portal: PublicImmutable<EthAddress, Context>,
        price: DelayedPublicMutable<u128, PRICE_DELAY_S, Context>,
        last_updated_at: PublicMutable<u64, Context>,
    }

    #[external("public")]
    #[initializer]
    fn constructor(portal: EthAddress) {
        self.storage.portal.initialize(portal);
    }

    #[external("public")]
    fn update_price(price: u128, updated_at: u64, leaf_index: Field) {
        let portal = self.storage.portal.read();
        self.context.consume_l1_to_l2_message(super::content_hash(price, updated_at), [0], portal, leaf_index);
        assert(updated_at > self.storage.last_updated_at.read(), "stale price");
        self.storage.last_updated_at.write(updated_at);
        self.storage.price.schedule_value_change(price);
    }

    #[external("public")]
    #[view]
    fn get_price_public() -> u128 {
        self.storage.price.get_current_value()
    }

    #[external("public")]
    #[view]
    fn get_scheduled_price() -> (u128, u64) {
        self.storage.price.get_scheduled_value()
    }

    #[external("private")]
    #[view]
    fn get_price_private() -> u128 {
        self.storage.price.get_current_value()
    }
}
