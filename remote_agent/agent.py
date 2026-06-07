# Standard ADK agent entrypoint file.
# The ADK CLI deploy tool expects to find an 'agent' variable in this file.
from remote_agent.remote_agent import remote_data_agent as agent
root_agent = agent

