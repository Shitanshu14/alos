from app.services.linked_motion import linked_from_scene, narrate_linked_motion, plan_linked_motion
from app.services.visual_scene import draw_diagram, plan_visual


COUNTERWEIGHTS = (
    "The loads are connected by a rope over a fixed wheel. "
    "The heavier weight moves down and the lighter weight moves up."
)


def test_cable_moves_its_two_endpoints_equal_distances_in_opposite_directions():
    scene = plan_visual("वज़न देखो।", source=COUNTERWEIGHTS)
    assert scene["layout"] == "linked_motion"
    motion = scene["relationship"]
    assert (motion.left, motion.right) == ("Heavier weight", "Lighter weight")
    start, end = motion.points(0), motion.points(1)
    assert end[0][1] - start[0][1] == start[1][1] - end[1][1] > 0
    assert draw_diagram(scene, 0).tobytes() != draw_diagram(scene, 1).tobytes()


def test_rigid_connection_keeps_spacing_while_both_objects_move():
    motion = plan_linked_motion("The cart and the trailer are joined by a rigid bar. Both move right.")
    start, end = motion.points(0), motion.points(1)
    assert end[0][0] - start[0][0] == end[1][0] - start[1][0] > 0


def test_direction_without_a_connection_does_not_create_a_link():
    assert plan_linked_motion("The bird moves up while the ball moves down.") is None


def test_linked_narration_keeps_both_directions_and_rejects_extra_facts():
    text = narrate_linked_motion(COUNTERWEIGHTS)
    assert "fixed wheel" in text and "Heavier weight नीचे" in text and "Lighter weight ऊपर" in text
    assert narrate_linked_motion(COUNTERWEIGHTS + " The wheel makes a sound.") is None


def test_interlocking_gears_keep_fixed_centers_and_rotate():
    source = "Two gears mesh. The first gear turns clockwise and the second gear turns in the opposite direction."
    plan = plan_visual("Gear motion", source=source)
    motion = plan["relationship"]
    assert motion.connector == "meshed_gears"
    assert motion.points(0) == motion.points(.5)
    assert draw_diagram(plan, 0).tobytes() != draw_diagram(plan, .4).tobytes()
    assert "दूसरा gear counterclockwise" in narrate_linked_motion(source)


def test_model_cannot_add_mechanical_connection_without_source_evidence():
    assert linked_from_scene("The cart moves right.", ["Cart", "Trailer"], "rigid_link", "right") is None
    assert linked_from_scene(
        "The carts are joined by a bar. Both move right.", ["Cart", "Trailer"], "rigid_link", "right"
    )
