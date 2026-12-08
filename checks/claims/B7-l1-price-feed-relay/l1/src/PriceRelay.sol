// SPDX-License-Identifier: Apache-2.0
pragma solidity >=0.8.27;

// B7: a mock L1 price feed and a minimal portal that relays its value to an L2 contract through
// the rollup Inbox. Self-contained (no Aztec imports) so it builds with plain forge.

struct L2Actor {
  bytes32 actor;
  uint256 version;
}

interface IInbox {
  function sendL2Message(L2Actor memory _recipient, bytes32 _content, bytes32 _secretHash)
    external
    returns (bytes32, uint256);
}

contract MockFeed {
  uint256 public price;
  uint256 public updatedAt;

  function setPrice(uint256 _price) external {
    price = _price;
    updatedAt = block.timestamp;
  }
}

contract PriceRelay {
  IInbox public immutable inbox;
  uint256 public immutable rollupVersion;
  MockFeed public immutable feed;
  bytes32 public immutable secretHash; // hash of the public secret [0]: anyone may consume on L2
  bytes32 public l2Oracle;

  event PriceSent(bytes32 key, uint256 index, uint256 price, uint256 updatedAt);

  constructor(address _inbox, uint256 _rollupVersion, address _feed, bytes32 _secretHash) {
    inbox = IInbox(_inbox);
    rollupVersion = _rollupVersion;
    feed = MockFeed(_feed);
    secretHash = _secretHash;
  }

  // Set once; the L2 oracle is deployed after this portal (its constructor takes the portal address).
  function setL2Oracle(bytes32 _l2Oracle) external {
    require(l2Oracle == bytes32(0), "already set");
    l2Oracle = _l2Oracle;
  }

  // Anyone may call: the value comes from the feed, not from the caller.
  function pushPrice() external returns (bytes32 key, uint256 index) {
    uint256 p = feed.price();
    uint256 t = feed.updatedAt();
    bytes32 content = sha256ToField(abi.encodeWithSignature("price(uint256,uint256)", p, t));
    (key, index) = inbox.sendL2Message(L2Actor(l2Oracle, rollupVersion), content, secretHash);
    emit PriceSent(key, index, p, t);
  }

  function sha256ToField(bytes memory _data) internal pure returns (bytes32) {
    return bytes32(bytes.concat(new bytes(1), bytes31(sha256(_data))));
  }
}
