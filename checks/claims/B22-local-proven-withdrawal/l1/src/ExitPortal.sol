// SPDX-License-Identifier: Apache-2.0
pragma solidity >=0.8.27;

// B22: an L1 portal that consumes an L2-to-L1 message from the rollup Outbox (self-contained ABI types).
struct L2Actor {
  bytes32 actor;
  uint256 version;
}

struct L1Actor {
  address actor;
  uint256 chainId;
}

struct L2ToL1Msg {
  L2Actor sender;
  L1Actor recipient;
  bytes32 content;
}

interface IOutbox {
  function consume(L2ToL1Msg calldata _message, uint256 _epoch, uint256 _numCheckpointsInEpoch, uint256 _leafIndex, bytes32[] calldata _path) external;
}

contract ExitPortal {
  IOutbox public immutable outbox;
  uint256 public immutable rollupVersion;
  bytes32 public l2Sender;
  uint256 public consumed;

  constructor(address _outbox, uint256 _rollupVersion) {
    outbox = IOutbox(_outbox);
    rollupVersion = _rollupVersion;
  }

  function setL2Sender(bytes32 _l2Sender) external {
    require(l2Sender == bytes32(0), "already set");
    l2Sender = _l2Sender;
  }

  function withdraw(bytes32 _content, uint256 _epoch, uint256 _numCheckpointsInEpoch, uint256 _leafIndex, bytes32[] calldata _path) external {
    L2ToL1Msg memory m = L2ToL1Msg(L2Actor(l2Sender, rollupVersion), L1Actor(address(this), block.chainid), _content);
    outbox.consume(m, _epoch, _numCheckpointsInEpoch, _leafIndex, _path);
    consumed += 1;
  }
}
