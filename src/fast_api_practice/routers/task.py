# create task - > title, estimated_minutes, user's  info (user.id)
# view tasks -> since we assume there is a single user, doesn't matter if we filter by user.id or not, still filter by it
# change status -> this is most active function I guess. It has a lot of communication with time_logs
# delete task -> remove task -> it also remove all the associated time_logs to it.
# update task -> we want to keep the title same, but estimated_minutes can be updated as prior estiamte may fail
