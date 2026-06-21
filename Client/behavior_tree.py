from __future__ import annotations
from abc import ABC, abstractmethod
from enum import IntEnum
from input import InputState, InputButton


class NodeStatus(IntEnum):
    SUCCESS = 0
    FAILURE = 1
    RUNNING = 2


class Blackboard:
    def __init__(self):
        self.my_health = 100
        self.opp_health = 100
        self.distance = 0
        self.my_x = 0
        self.opp_x = 0
        self.my_facing_right = True
        self.my_is_attacking = False
        self.opp_is_attacking = False
        self.my_punch_cd = 0
        self.my_kick_cd = 0
        self.my_special_cd = 0
        self.my_hit_stun = 0
        self.opp_hit_stun = 0
        self.my_is_grounded = True
        self.screen_width = 960
        self.frame = 0
        self.action_timer = 0
        self.current_action = None


class BTNode(ABC):
    @abstractmethod
    def tick(self, bb: Blackboard) -> NodeStatus:
        pass


class Selector(BTNode):
    def __init__(self, children: list[BTNode], name: str = ""):
        self.children = children
        self.name = name
        self._running_child = -1

    def tick(self, bb: Blackboard) -> NodeStatus:
        start = self._running_child if self._running_child >= 0 else 0
        for i in range(start, len(self.children)):
            status = self.children[i].tick(bb)
            if status == NodeStatus.RUNNING:
                self._running_child = i
                return NodeStatus.RUNNING
            if status == NodeStatus.SUCCESS:
                self._running_child = -1
                return NodeStatus.SUCCESS
        self._running_child = -1
        return NodeStatus.FAILURE


class Sequence(BTNode):
    def __init__(self, children: list[BTNode], name: str = ""):
        self.children = children
        self.name = name
        self._running_child = -1

    def tick(self, bb: Blackboard) -> NodeStatus:
        start = self._running_child if self._running_child >= 0 else 0
        for i in range(start, len(self.children)):
            status = self.children[i].tick(bb)
            if status == NodeStatus.RUNNING:
                self._running_child = i
                return NodeStatus.RUNNING
            if status == NodeStatus.FAILURE:
                self._running_child = -1
                return NodeStatus.FAILURE
        self._running_child = -1
        return NodeStatus.SUCCESS


class Condition(BTNode):
    def __init__(self, predicate, name: str = ""):
        self.predicate = predicate
        self.name = name

    def tick(self, bb: Blackboard) -> NodeStatus:
        return NodeStatus.SUCCESS if self.predicate(bb) else NodeStatus.FAILURE


class Action(BTNode):
    def __init__(self, execute_fn, name: str = ""):
        self.execute_fn = execute_fn
        self.name = name

    def tick(self, bb: Blackboard) -> NodeStatus:
        return self.execute_fn(bb)


class Inverter(BTNode):
    def __init__(self, child: BTNode):
        self.child = child

    def tick(self, bb: Blackboard) -> NodeStatus:
        status = self.child.tick(bb)
        if status == NodeStatus.SUCCESS:
            return NodeStatus.FAILURE
        if status == NodeStatus.FAILURE:
            return NodeStatus.SUCCESS
        return NodeStatus.RUNNING


class RepeatUntilFail(BTNode):
    def __init__(self, child: BTNode):
        self.child = child

    def tick(self, bb: Blackboard) -> NodeStatus:
        status = self.child.tick(bb)
        if status == NodeStatus.FAILURE:
            return NodeStatus.FAILURE
        return NodeStatus.RUNNING


def _make_input(buttons: list[InputButton]) -> InputState:
    state = InputState()
    for btn in buttons:
        state.buttons[btn] = True
    return state


def _approach_action(bb: Blackboard) -> NodeStatus:
    if bb.distance > 70:
        if bb.my_facing_right:
            return Action(lambda b: NodeStatus.SUCCESS if b.action_timer > 0 else _start_timer(b, _make_input([InputButton.RIGHT]), 3), "approach_right").tick(bb)
        else:
            return Action(lambda b: NodeStatus.SUCCESS if b.action_timer > 0 else _start_timer(b, _make_input([InputButton.LEFT]), 3), "approach_left").tick(bb)
    return NodeStatus.SUCCESS


def _retreat_action(bb: Blackboard) -> NodeStatus:
    if bb.distance < 200:
        if bb.my_facing_right:
            return Action(lambda b: NodeStatus.SUCCESS if b.action_timer > 0 else _start_timer(b, _make_input([InputButton.LEFT]), 4), "retreat_left").tick(bb)
        else:
            return Action(lambda b: NodeStatus.SUCCESS if b.action_timer > 0 else _start_timer(b, _make_input([InputButton.RIGHT]), 4), "retreat_right").tick(bb)
    return NodeStatus.SUCCESS


def _start_timer(bb: Blackboard, action: InputState, frames: int) -> NodeStatus:
    bb.current_action = action
    bb.action_timer = frames
    return NodeStatus.RUNNING


def _punch_action(bb: Blackboard) -> NodeStatus:
    if bb.my_punch_cd > 0:
        return NodeStatus.FAILURE
    bb.current_action = _make_input([InputButton.PUNCH])
    bb.action_timer = 1
    return NodeStatus.SUCCESS


def _kick_action(bb: Blackboard) -> NodeStatus:
    if bb.my_kick_cd > 0:
        return NodeStatus.FAILURE
    bb.current_action = _make_input([InputButton.KICK])
    bb.action_timer = 1
    return NodeStatus.SUCCESS


def _block_action(bb: Blackboard) -> NodeStatus:
    if bb.my_facing_right:
        bb.current_action = _make_input([InputButton.LEFT])
    else:
        bb.current_action = _make_input([InputButton.RIGHT])
    bb.action_timer = 5
    return NodeStatus.RUNNING


def _jump_action(bb: Blackboard) -> NodeStatus:
    bb.current_action = _make_input([InputButton.UP])
    bb.action_timer = 1
    return NodeStatus.SUCCESS


def _idle_action(bb: Blackboard) -> NodeStatus:
    bb.current_action = InputState()
    bb.action_timer = 1
    return NodeStatus.SUCCESS


def _crouch_block_action(bb: Blackboard) -> NodeStatus:
    if bb.my_facing_right:
        bb.current_action = _make_input([InputButton.DOWN, InputButton.LEFT])
    else:
        bb.current_action = _make_input([InputButton.DOWN, InputButton.RIGHT])
    bb.action_timer = 8
    return NodeStatus.RUNNING


class FightAI:
    def __init__(self):
        self.blackboard = Blackboard()
        self._last_output = InputState()
        self._timer = 0
        self._tree = self._build_tree()

    def _build_tree(self) -> BTNode:
        low_health = Condition(lambda bb: bb.my_health < 30, "low_health")
        opp_attacking = Condition(lambda bb: bb.opp_is_attacking, "opp_attacking")
        close_range = Condition(lambda bb: bb.distance < 90, "close_range")
        mid_range = Condition(lambda bb: bb.distance < 200, "mid_range")
        far_range = Condition(lambda bb: bb.distance >= 200, "far_range")
        opp_stunned = Condition(lambda bb: bb.opp_hit_stun > 0, "opp_stunned")
        at_wall = Condition(lambda bb: bb.my_x < 30 or bb.my_x > bb.screen_width - 80, "at_wall")
        healthy = Condition(lambda bb: bb.my_health > 60, "healthy")
        punch_ready = Condition(lambda bb: bb.my_punch_cd <= 0, "punch_ready")
        kick_ready = Condition(lambda bb: bb.my_kick_cd <= 0, "kick_ready")
        not_stunned = Condition(lambda bb: bb.my_hit_stun <= 0, "not_stunned")

        attack_combo = Sequence([
            not_stunned,
            opp_stunned,
            Selector([
                Sequence([kick_ready, Action(_kick_action, "combo_kick")]),
                Sequence([punch_ready, Action(_punch_action, "combo_punch")]),
            ], "combo_select"),
        ], "attack_combo")

        attack_close = Sequence([
            not_stunned,
            close_range,
            Selector([
                Sequence([kick_ready, Action(_kick_action, "close_kick")]),
                Sequence([punch_ready, Action(_punch_action, "close_punch")]),
            ], "close_attack_select"),
        ], "attack_close")

        attack_mid = Sequence([
            not_stunned,
            mid_range,
            Action(_approach_action, "approach_mid"),
        ], "attack_mid")

        defend_low = Sequence([
            low_health,
            Selector([
                Sequence([opp_attacking, Action(_crouch_block_action, "crouch_block")]),
                Sequence([at_wall, Action(_jump_action, "jump_escape")]),
                Action(_retreat_action, "retreat_low"),
            ], "defend_select"),
        ], "defend_low")

        defend_opp_attack = Sequence([
            opp_attacking,
            Selector([
                Sequence([close_range, Action(_block_action, "block")]),
                Action(_retreat_action, "retreat_opp_attack"),
            ], "react_defend"),
        ], "defend_opp_attack")

        retreat_far = Sequence([
            far_range,
            healthy,
            Action(_approach_action, "approach_far"),
        ], "approach_far")

        idle_node = Action(_idle_action, "idle")

        root = Selector([
            defend_low,
            defend_opp_attack,
            attack_combo,
            attack_close,
            attack_mid,
            retreat_far,
            idle_node,
        ], "root")

        return root

    def update(self, my_char, opp_char) -> InputState:
        bb = self.blackboard

        bb.my_health = my_char.health
        bb.opp_health = opp_char.health
        bb.my_x = my_char.x
        bb.opp_x = opp_char.x
        bb.my_facing_right = my_char.facing_right
        bb.my_is_attacking = my_char.is_attacking()
        bb.opp_is_attacking = opp_char.is_attacking()
        bb.my_punch_cd = my_char.punch_cooldown
        bb.my_kick_cd = my_char.kick_cooldown
        bb.my_special_cd = my_char.special_cooldown
        bb.my_hit_stun = my_char.hit_stun
        bb.opp_hit_stun = opp_char.hit_stun
        bb.my_is_grounded = my_char.is_grounded
        bb.distance = abs(my_char.x - opp_char.x)

        if self._timer > 0:
            self._timer -= 1
            return self._last_output

        bb.current_action = None
        bb.action_timer = 0

        self._tree.tick(bb)

        if bb.current_action is not None:
            self._last_output = bb.current_action
            self._timer = bb.action_timer - 1
            return bb.current_action
        else:
            self._last_output = InputState()
            return InputState()
