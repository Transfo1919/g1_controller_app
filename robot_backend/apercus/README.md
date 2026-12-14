# Aperçus 3D des gestes

Ce que montre l'app quand on ouvre l'aperçu d'un geste : une vidéo MuJoCo du G1 29 DoF avec les mains Inspire RH56DFTP, générée par `render_gesture_video.py` et mise en cache sur le robot (`preview_cache/`). Seuls les bras bougent, comme sur le vrai robot.

Chaque planche montre les 4 caméras de l'app (face, trois quarts, profil droit, dessus) à 5 instants du geste. Générée par `outils_gestes/documenter_apercus.py`.

Colonnes : **Vérification** reprend le statut de `outils_gestes/verification/RAPPORT.md` (collisions, vitesse, butées) ; **Contrôle aperçu** dit si les 4 vidéos existent, ont la bonne durée, montrent le robot, et si les bras bougent.

111 gestes, 100 aperçus sans remarque.

| Catégorie | Geste | Durée (s) | Vérification | Contrôle aperçu | Planche |
|---|---|---|---|---|---|
| ACCAD_retargeted | A14_-_stand_to_skip_stageii_gmr.pkl | 5.2 | OK | OK | [voir](planches/ACCAD_retargeted/A14_-_stand_to_skip_stageii_gmr.jpg) |
| ACCAD_retargeted | A15_-_skip_to_stand_stageii_gmr.pkl | 4.3 | OK | OK | [voir](planches/ACCAD_retargeted/A15_-_skip_to_stand_stageii_gmr.jpg) |
| ACCAD_retargeted | A1-_Stand_stageii_gmr.pkl | 3.8 | OK | bras quasi immobiles (amplitude < 0,15 rad) | [voir](planches/ACCAD_retargeted/A1-_Stand_stageii_gmr.jpg) |
| ACCAD_retargeted | A1_-_Stand_stageii_gmr.pkl | 3.0 | OK | bras quasi immobiles (amplitude < 0,15 rad) | [voir](planches/ACCAD_retargeted/A1_-_Stand_stageii_gmr.jpg) |
| ACCAD_retargeted | A2-_Sway_stageii_gmr.pkl | 10.7 | OK | bras quasi immobiles (amplitude < 0,15 rad) | [voir](planches/ACCAD_retargeted/A2-_Sway_stageii_gmr.jpg) |
| ACCAD_retargeted | A2_-_Sway_stageii_gmr.pkl | 12.0 | OK | OK | [voir](planches/ACCAD_retargeted/A2_-_Sway_stageii_gmr.jpg) |
| ACCAD_retargeted | A3-_Swing_arms_stageii_gmr.pkl | 10.7 | OK | OK | [voir](planches/ACCAD_retargeted/A3-_Swing_arms_stageii_gmr.jpg) |
| ACCAD_retargeted | A3_-_Swing_stageii_gmr.pkl | 14.5 | OK | OK | [voir](planches/ACCAD_retargeted/A3_-_Swing_stageii_gmr.jpg) |
| ACCAD_retargeted | A4-_Look_Around_stageii_gmr.pkl | 16.1 | OK | OK | [voir](planches/ACCAD_retargeted/A4-_Look_Around_stageii_gmr.jpg) |
| ACCAD_retargeted | A4_-_look_stageii_gmr.pkl | 21.3 | OK | OK | [voir](planches/ACCAD_retargeted/A4_-_look_stageii_gmr.jpg) |
| ACCAD_retargeted | A9-_Lie_stageii_gmr.pkl | 3.1 | OK | bras quasi immobiles (amplitude < 0,15 rad) | [voir](planches/ACCAD_retargeted/A9-_Lie_stageii_gmr.jpg) |
| ACCAD_retargeted | B10_-_walk_turn_left_(45)_stageii_gmr.pkl | 7.9 | OK | OK | [voir](planches/ACCAD_retargeted/B10_-_walk_turn_left_(45)_stageii_gmr.jpg) |
| ACCAD_retargeted | B11_-_walk_turn_left_(135)_stageii_gmr.pkl | 9.4 | OK | OK | [voir](planches/ACCAD_retargeted/B11_-_walk_turn_left_(135)_stageii_gmr.jpg) |
| ACCAD_retargeted | B12_-_walk_turn_right_(90)_stageii_gmr.pkl | 7.8 | OK | OK | [voir](planches/ACCAD_retargeted/B12_-_walk_turn_right_(90)_stageii_gmr.jpg) |
| ACCAD_retargeted | B13_-_walk_turn_right_(45)_stageii_gmr.pkl | 8.3 | OK | OK | [voir](planches/ACCAD_retargeted/B13_-_walk_turn_right_(45)_stageii_gmr.jpg) |
| ACCAD_retargeted | B14_-_walk_turn_right_(135)_stageii_gmr.pkl | 9.0 | OK | OK | [voir](planches/ACCAD_retargeted/B14_-_walk_turn_right_(135)_stageii_gmr.jpg) |
| ACCAD_retargeted | B15_-_walk_turn_around_(same_direction)_stageii_gmr.pkl | 10.6 | OK | OK | [voir](planches/ACCAD_retargeted/B15_-_walk_turn_around_(same_direction)_stageii_gmr.jpg) |
| ACCAD_retargeted | B16_-_walk_turn_change_direction_stageii_gmr.pkl | 11.0 | OK | OK | [voir](planches/ACCAD_retargeted/B16_-_walk_turn_change_direction_stageii_gmr.jpg) |
| ACCAD_retargeted | B1_-_stand_to_walk_stageii_gmr.pkl | 6.2 | OK | OK | [voir](planches/ACCAD_retargeted/B1_-_stand_to_walk_stageii_gmr.jpg) |
| ACCAD_retargeted | B20_-_walk_with_box_stageii_gmr.pkl | 4.3 | OK | OK | [voir](planches/ACCAD_retargeted/B20_-_walk_with_box_stageii_gmr.jpg) |
| ACCAD_retargeted | B22_-_side_step_left_stageii_gmr.pkl | 9.2 | OK | OK | [voir](planches/ACCAD_retargeted/B22_-_side_step_left_stageii_gmr.jpg) |
| ACCAD_retargeted | B27_-skip_to_walk1_stageii_gmr.pkl | 6.7 | OK | OK | [voir](planches/ACCAD_retargeted/B27_-skip_to_walk1_stageii_gmr.jpg) |
| ACCAD_retargeted | B2_-_walk_to_stand_stageii_gmr.pkl | 5.7 | OK | OK | [voir](planches/ACCAD_retargeted/B2_-_walk_to_stand_stageii_gmr.jpg) |
| ACCAD_retargeted | B2_-_walk_to_stand_t2_stageii_gmr.pkl | 4.9 | OK | OK | [voir](planches/ACCAD_retargeted/B2_-_walk_to_stand_t2_stageii_gmr.jpg) |
| ACCAD_retargeted | B3_-_walk1_stageii_gmr.pkl | 7.6 | OK | OK | [voir](planches/ACCAD_retargeted/B3_-_walk1_stageii_gmr.jpg) |
| ACCAD_retargeted | B4_-_stand_to_walk_back_stageii_gmr.pkl | 7.6 | OK | OK | [voir](planches/ACCAD_retargeted/B4_-_stand_to_walk_back_stageii_gmr.jpg) |
| ACCAD_retargeted | B5_-_walk_backwards_stageii_gmr.pkl | 11.5 | OK | OK | [voir](planches/ACCAD_retargeted/B5_-_walk_backwards_stageii_gmr.jpg) |
| ACCAD_retargeted | B6_-_walk_backwards_to_stand_stageii_gmr.pkl | 8.2 | OK | OK | [voir](planches/ACCAD_retargeted/B6_-_walk_backwards_to_stand_stageii_gmr.jpg) |
| ACCAD_retargeted | B7_-_walk_backwards_turn_forwards_stageii_gmr.pkl | 8.7 | OK | OK | [voir](planches/ACCAD_retargeted/B7_-_walk_backwards_turn_forwards_stageii_gmr.jpg) |
| ACCAD_retargeted | B9_-_walk_turn_left_(90)_stageii_gmr.pkl | 7.1 | OK | OK | [voir](planches/ACCAD_retargeted/B9_-_walk_turn_left_(90)_stageii_gmr.jpg) |
| ACCAD_retargeted | D3_-_Conversation_Gestures_stageii_gmr.pkl | 50.7 | OK | OK | [voir](planches/ACCAD_retargeted/D3_-_Conversation_Gestures_stageii_gmr.jpg) |
| ACCAD_retargeted | General_A1_-_Stand_stageii_gmr.pkl | 6.2 | OK | bras quasi immobiles (amplitude < 0,15 rad) | [voir](planches/ACCAD_retargeted/General_A1_-_Stand_stageii_gmr.jpg) |
| ACCAD_retargeted | General_A2_-_Sway_stageii_gmr.pkl | 9.0 | OK | bras quasi immobiles (amplitude < 0,15 rad) | [voir](planches/ACCAD_retargeted/General_A2_-_Sway_stageii_gmr.jpg) |
| ACCAD_retargeted | General_A2_-_Sway_t2_stageii_gmr.pkl | 9.4 | OK | bras quasi immobiles (amplitude < 0,15 rad) | [voir](planches/ACCAD_retargeted/General_A2_-_Sway_t2_stageii_gmr.jpg) |
| ACCAD_retargeted | General_A2_-_Sway_t3_stageii_gmr.pkl | 9.7 | OK | bras quasi immobiles (amplitude < 0,15 rad) | [voir](planches/ACCAD_retargeted/General_A2_-_Sway_t3_stageii_gmr.jpg) |
| ACCAD_retargeted | General_A3_-_Swing_Arms_While_Stand_stageii_gmr.pkl | 5.7 | OK | OK | [voir](planches/ACCAD_retargeted/General_A3_-_Swing_Arms_While_Stand_stageii_gmr.jpg) |
| ACCAD_retargeted | General_A4_-_Look_Around_stageii_gmr.pkl | 16.0 | OK | OK | [voir](planches/ACCAD_retargeted/General_A4_-_Look_Around_stageii_gmr.jpg) |
| ACCAD_retargeted | General_A9_-__Lie_Down_stageii_gmr.pkl | 11.6 | OK | OK | [voir](planches/ACCAD_retargeted/General_A9_-__Lie_Down_stageii_gmr.jpg) |
| ACCAD_retargeted | General_A9_-___Lie_(forward)_stageii_gmr.pkl | 2.4 | OK | bras quasi immobiles (amplitude < 0,15 rad) | [voir](planches/ACCAD_retargeted/General_A9_-___Lie_(forward)_stageii_gmr.jpg) |
| ACCAD_retargeted | Walk_B10_-_Walk_turn_left_45_stageii_gmr.pkl | 8.4 | OK | OK | [voir](planches/ACCAD_retargeted/Walk_B10_-_Walk_turn_left_45_stageii_gmr.jpg) |
| ACCAD_retargeted | Walk_B13_-_Walk_turn_right_45_stageii_gmr.pkl | 9.3 | OK | OK | [voir](planches/ACCAD_retargeted/Walk_B13_-_Walk_turn_right_45_stageii_gmr.jpg) |
| ACCAD_retargeted | Walk_B15_-_Walk_turn_around_stageii_gmr.pkl | 11.4 | OK | OK | [voir](planches/ACCAD_retargeted/Walk_B15_-_Walk_turn_around_stageii_gmr.jpg) |
| ACCAD_retargeted | Walk_B16_-_Walk_turn_change_stageii_gmr.pkl | 12.1 | OK | OK | [voir](planches/ACCAD_retargeted/Walk_B16_-_Walk_turn_change_stageii_gmr.jpg) |
| ACCAD_retargeted | Walk_B22_-_Side_step_left_stageii_gmr.pkl | 4.6 | OK | OK | [voir](planches/ACCAD_retargeted/Walk_B22_-_Side_step_left_stageii_gmr.jpg) |
| ACCAD_retargeted | Walk_B23_-_Side_step_right_stageii_gmr.pkl | 3.6 | OK | OK | [voir](planches/ACCAD_retargeted/Walk_B23_-_Side_step_right_stageii_gmr.jpg) |
| ACCAD_retargeted | Walk_B4_-_Stand_to_Walk_Back_stageii_gmr.pkl | 13.0 | OK | OK | [voir](planches/ACCAD_retargeted/Walk_B4_-_Stand_to_Walk_Back_stageii_gmr.jpg) |
| kungfu_retargeted | Bruce_Lee_pose_gmr.pkl | 11.0 | ATTENTION | OK | [voir](planches/kungfu_retargeted/Bruce_Lee_pose_gmr.jpg) |
| kungfu_retargeted | Horse-stance_pose_gmr.pkl | 7.0 | ATTENTION | OK | [voir](planches/kungfu_retargeted/Horse-stance_pose_gmr.jpg) |
| kungfu_retargeted | Horse-stance_punch_gmr.pkl | 6.7 | OK | OK | [voir](planches/kungfu_retargeted/Horse-stance_punch_gmr.jpg) |
| kungfu_retargeted | Roundhouse_kick_gmr.pkl | 5.3 | ATTENTION | OK | [voir](planches/kungfu_retargeted/Roundhouse_kick_gmr.jpg) |
| kungfu_retargeted | Side_kick_gmr.pkl | 6.0 | OK | OK | [voir](planches/kungfu_retargeted/Side_kick_gmr.jpg) |
| NPZ_ | ab_bicycle_001__A359.pkl | 11.6 | OK | OK | [voir](planches/NPZ_/ab_bicycle_001__A359.jpg) |
| NPZ_ | avoid_bump_let_go_R_003__A460.pkl | 14.0 | ATTENTION | OK | [voir](planches/NPZ_/avoid_bump_let_go_R_003__A460.jpg) |
| NPZ_ | axe_cutting_tree_horizontal_R_004__A355.pkl | 10.3 | ATTENTION | OK | [voir](planches/NPZ_/axe_cutting_tree_horizontal_R_004__A355.jpg) |
| NPZ_ | big_heavy_one_hand_front_high_to_front_low_R_001__A524.pkl | 8.4 | ATTENTION | OK | [voir](planches/NPZ_/big_heavy_one_hand_front_high_to_front_low_R_001__A524.jpg) |
| NPZ_ | big_heavy_one_hand_front_low_to_front_high_R_001__A524.pkl | 10.2 | ATTENTION | OK | [voir](planches/NPZ_/big_heavy_one_hand_front_low_to_front_high_R_001__A524.jpg) |
| NPZ_ | big_heavy_two_hands_front_high_to_front_high_R_001__A524.pkl | 7.1 | ATTENTION | OK | [voir](planches/NPZ_/big_heavy_two_hands_front_high_to_front_high_R_001__A524.jpg) |
| NPZ_ | big_light_one_hand_idle_turn_270_R_002__A508 (1).pkl | 6.4 | OK | OK | [voir](planches/NPZ_/big_light_one_hand_idle_turn_270_R_002__A508%20(1).jpg) |
| NPZ_ | big_light_one_hand_idle_turn_270_R_002__A508.pkl | 6.4 | OK | OK | [voir](planches/NPZ_/big_light_one_hand_idle_turn_270_R_002__A508.jpg) |
| NPZ_ | big_light_two_hands_put_down_right_side_high_R_001__A520.pkl | 7.6 | ATTENTION | OK | [voir](planches/NPZ_/big_light_two_hands_put_down_right_side_high_R_001__A520.jpg) |
| NPZ_ | bump_into_sb_excuse_walk_ff_270_R_001__A460.pkl | 16.9 | ATTENTION | OK | [voir](planches/NPZ_/bump_into_sb_excuse_walk_ff_270_R_001__A460.jpg) |
| NPZ_ | bump_into_small_obstacle_kick_walk_ff_270_R_003__A460 (1).pkl | 13.2 | ATTENTION | OK | [voir](planches/NPZ_/bump_into_small_obstacle_kick_walk_ff_270_R_003__A460%20(1).jpg) |
| NPZ_ | bump_into_small_obstacle_kick_walk_ff_270_R_003__A460.pkl | 13.2 | ATTENTION | OK | [voir](planches/NPZ_/bump_into_small_obstacle_kick_walk_ff_270_R_003__A460.jpg) |
| NPZ_ | bump_into_small_obstacle_stop_walk_ff_270_R_001__A460.pkl | 6.4 | ATTENTION | OK | [voir](planches/NPZ_/bump_into_small_obstacle_stop_walk_ff_270_R_001__A460.jpg) |
| NPZ_ | bump_into_small_obstacle_swear_walk_ff_270_R_001__A460.pkl | 14.7 | ATTENTION | OK | [voir](planches/NPZ_/bump_into_small_obstacle_swear_walk_ff_270_R_001__A460.jpg) |
| NPZ_ | casual_greeting_R_001__A428.pkl | 4.1 | OK | OK | [voir](planches/NPZ_/casual_greeting_R_001__A428.jpg) |
| NPZ_ | cellphone_typing_sequence_one_hand_idle_R_001__A423.pkl | 16.3 | OK | OK | [voir](planches/NPZ_/cellphone_typing_sequence_one_hand_idle_R_001__A423.jpg) |
| NPZ_ | cigarette_pick_up_R_002__A456.pkl | 19.8 | ATTENTION | OK | [voir](planches/NPZ_/cigarette_pick_up_R_002__A456.jpg) |
| NPZ_ | cough_tuberculosis_R_001__A500.pkl | 12.3 | OK | OK | [voir](planches/NPZ_/cough_tuberculosis_R_001__A500.jpg) |
| NPZ_ | crouch_cupboard_low_out_high_loot_R_001__A283.pkl | 13.5 | ATTENTION | OK | [voir](planches/NPZ_/crouch_cupboard_low_out_high_loot_R_001__A283.jpg) |
| NPZ_ | crutches_walk_arc_cw_loop_R_001__A516.pkl | 11.3 | OK | OK | [voir](planches/NPZ_/crutches_walk_arc_cw_loop_R_001__A516.jpg) |
| NPZ_ | crutch_walk_ff_stop_360_R_001__A516.pkl | 12.2 | OK | OK | [voir](planches/NPZ_/crutch_walk_ff_stop_360_R_001__A516.jpg) |
| NPZ_ | dancing_routine_2_001__A021.pkl | 7.8 | OK | OK | [voir](planches/NPZ_/dancing_routine_2_001__A021.jpg) |
| NPZ_ | drinking_standing_mug_R_001__A282.pkl | 11.0 | OK | OK | [voir](planches/NPZ_/drinking_standing_mug_R_001__A282.jpg) |
| NPZ_ | fishing_standing_loop_R_001__A500.pkl | 21.1 | OK | OK | [voir](planches/NPZ_/fishing_standing_loop_R_001__A500.jpg) |
| NPZ_ | h_b_w_stand_270_start_001__A304.pkl | 5.8 | OK | OK | [voir](planches/NPZ_/h_b_w_stand_270_start_001__A304.jpg) |
| NPZ_ | hifive_jump_R_001__A428.pkl | 3.7 | ATTENTION | OK | [voir](planches/NPZ_/hifive_jump_R_001__A428.jpg) |
| NPZ_ | high_horizontal_handle_vertical_lever_over_back_001__A480.pkl | 6.7 | ATTENTION | OK | [voir](planches/NPZ_/high_horizontal_handle_vertical_lever_over_back_001__A480.jpg) |
| NPZ_ | hurry_idle_001__A277.pkl | 10.1 | OK | bras quasi immobiles (amplitude < 0,15 rad) | [voir](planches/NPZ_/hurry_idle_001__A277.jpg) |
| NPZ_ | idle_right_R_001__A234.pkl | 20.2 | OK | bras quasi immobiles (amplitude < 0,15 rad) | [voir](planches/NPZ_/idle_right_R_001__A234.jpg) |
| NPZ_ | inchworm_001__A359.pkl | 7.1 | ATTENTION | OK | [voir](planches/NPZ_/inchworm_001__A359.jpg) |
| NPZ_ | injured_R_leg_idle_turn_270_001__A069.pkl | 4.7 | OK | OK | [voir](planches/NPZ_/injured_R_leg_idle_turn_270_001__A069.jpg) |
| NPZ_ | injured_R_leg_turn_walk_360_001__A069.pkl | 7.3 | OK | OK | [voir](planches/NPZ_/injured_R_leg_turn_walk_360_001__A069.jpg) |
| NPZ_ | injured_R_leg_walk_ff_stop_225_001__A069.pkl | 4.2 | OK | OK | [voir](planches/NPZ_/injured_R_leg_walk_ff_stop_225_001__A069.jpg) |
| NPZ_ | medium_heavy_one_hand_behind_medium_to_behind_high_R_001__A520.pkl | 5.5 | ATTENTION | OK | [voir](planches/NPZ_/medium_heavy_one_hand_behind_medium_to_behind_high_R_001__A520.jpg) |
| NPZ_ | medium_heavy_two_hands_front_medium_to_behind_medium_R_001__A520.pkl | 5.7 | OK | OK | [voir](planches/NPZ_/medium_heavy_two_hands_front_medium_to_behind_medium_R_001__A520.jpg) |
| NPZ_ | medium_light_two_hands_put_down_behind_high_R_001__A524.pkl | 3.7 | ATTENTION | OK | [voir](planches/NPZ_/medium_light_two_hands_put_down_behind_high_R_001__A524.jpg) |
| NPZ_ | mid_big_valve_cw_002__A484.pkl | 8.8 | ATTENTION | OK | [voir](planches/NPZ_/mid_big_valve_cw_002__A484.jpg) |
| NPZ_ | mid_vertical_handle_horizontal_lever_right_001__A484.pkl | 4.2 | OK | OK | [voir](planches/NPZ_/mid_vertical_handle_horizontal_lever_right_001__A484.jpg) |
| NPZ_ | mosquito_drive_away_R_001__A500.pkl | 6.2 | ATTENTION | OK | [voir](planches/NPZ_/mosquito_drive_away_R_001__A500.jpg) |
| NPZ_ | Neutral_stoop_down_001__A057.pkl | 6.8 | OK | OK | [voir](planches/NPZ_/Neutral_stoop_down_001__A057.jpg) |
| NPZ_ | operating_fridge_mid_in_R_001__A282.pkl | 10.2 | ATTENTION | OK | [voir](planches/NPZ_/operating_fridge_mid_in_R_001__A282.jpg) |
| NPZ_ | outside_door_handle_right_side_open_full_R_001__A512.pkl | 6.9 | ATTENTION | OK | [voir](planches/NPZ_/outside_door_handle_right_side_open_full_R_001__A512.jpg) |
| NPZ_ | outside_door_knob_right_side_face_slam_R_001__A512.pkl | 6.3 | ATTENTION | OK | [voir](planches/NPZ_/outside_door_knob_right_side_face_slam_R_001__A512.jpg) |
| NPZ_ | painful_stand_on_jog_ff_180_R_002__A460.pkl | 9.4 | ATTENTION | OK | [voir](planches/NPZ_/painful_stand_on_jog_ff_180_R_002__A460.jpg) |
| NPZ_ | rock_out_002__A484.pkl | 16.7 | ATTENTION | OK | [voir](planches/NPZ_/rock_out_002__A484.jpg) |
| NPZ_ | small_heavy_one_hand_pick_up_front_high_R_001__A520.pkl | 4.4 | OK | OK | [voir](planches/NPZ_/small_heavy_one_hand_pick_up_front_high_R_001__A520.jpg) |
| NPZ_ | surrender_stop_R_001__A468.pkl | 7.4 | ATTENTION | OK | [voir](planches/NPZ_/surrender_stop_R_001__A468.jpg) |
| NPZ_ | turn_jump_270_001__A046.pkl | 3.0 | ATTENTION | OK | [voir](planches/NPZ_/turn_jump_270_001__A046.jpg) |
| NPZ_ | walk_arc_cw_start_R_slow_001__A443.pkl | 9.4 | OK | OK | [voir](planches/NPZ_/walk_arc_cw_start_R_slow_001__A443.jpg) |
| NPZ_ | walk_big_dog_ff_225_stop_R_001__A492.pkl | 6.1 | ATTENTION | OK | [voir](planches/NPZ_/walk_big_dog_ff_225_stop_R_001__A492.jpg) |
| NPZ_ | walk_ff_loop_180_R_slow_001__A443.pkl | 8.0 | OK | OK | [voir](planches/NPZ_/walk_ff_loop_180_R_slow_001__A443.jpg) |
| NPZ_ | walk_ff_start_180_R_slow_001__A443.pkl | 9.8 | OK | OK | [voir](planches/NPZ_/walk_ff_start_180_R_slow_001__A443.jpg) |
| NPZ_ | walk_ff_stop_180_R_slow_001__A443.pkl | 8.1 | OK | OK | [voir](planches/NPZ_/walk_ff_stop_180_R_slow_001__A443.jpg) |
| video2robt | Arm Stretching_gmr.pkl | 8.9 | OK | OK | [voir](planches/video2robt/Arm%20Stretching_gmr.jpg) |
| video2robt | on_the_left.pkl | 2.1 | OK | OK | [voir](planches/video2robt/on_the_left.jpg) |
| video2robt | Salute_gmr.pkl | 2.9 | OK | OK | [voir](planches/video2robt/Salute_gmr.jpg) |
| video2robt | Talking On Phone_gmr.pkl | 38.8 | OK | OK | [voir](planches/video2robt/Talking%20On%20Phone_gmr.jpg) |
| video2robt | Taunt_gmr.pkl | 2.9 | OK | OK | [voir](planches/video2robt/Taunt_gmr.jpg) |
| video2robt | victory_pose.pkl | 5.2 | OK | OK | [voir](planches/video2robt/victory_pose.jpg) |
| video2robt | waist.pkl | 13.4 | OK | OK | [voir](planches/video2robt/waist.jpg) |
