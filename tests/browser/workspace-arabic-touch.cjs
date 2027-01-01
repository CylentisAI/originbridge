// Run the same coarse-pointer checks with an Arabic browser locale and the
// planner's explicit language control, including short landscape dialogs.
process.env.WORKSPACE_LANG = "ar"
require("./workspace-touch.cjs")
