import logging

from uuid import UUID


class NodeManager:
    """
    Specific store to manage nodes

    Notice that the interface is slightly different, due to the use of UUIDs as keys.
    Therefore no inheritance from tools.Store is implemented.
    """

    def __init__(self, store, config, types):
        self._store = store
        self._config = config
        self._types = types
        self._nodes = {}

        # create node instances of specific types
        for uuid, info in self._store.items():
            node_config = config.node_config(uuid)
            self._nodes[uuid] = self._make_node(UUID(uuid), info, node_config)

    def __len__(self):
        return len(self._nodes)

    def _make_node(self, uuid, info, node_config=None):
        typename = info.get("type")

        if node_config:
            user_typename = node_config.optional("type", typename)
            if user_typename != typename:
                logging.warning(
                    'Ignoring configured type "%s" for %s; onboarded type is "%s"', user_typename, uuid, typename
                )

        if typename is None or typename not in self._types:
            raise Exception(f'Invalid node type "{typename}" for {uuid}')

        # create node instance of specific type
        return self._types[typename](uuid, config=node_config, **info)

    def get(self, uuid):
        return self._nodes.get(str(uuid))

    def has(self, uuid):
        return str(uuid) in self._nodes

    def persist(self):
        # TODO: maybe update store instead of recreating it
        # this is currently necessary to reflect deletions
        self._store.reset()

        for node in self._nodes.values():
            self._store.set(str(node.uuid), node.yaml())
        self._store.persist()

    def add(self, node):
        if str(node.uuid) in self._nodes:
            logging.warning(f"Node {node} already exists")
        self._nodes[str(node.uuid)] = node

    def create(self, uuid, info):
        node_config = self._config.node_config(uuid)
        info = {**info, "type": node_config.optional("type", info.get("type"))}
        self.add(self._make_node(uuid, info, node_config))

    def rebuild(self, uuid):
        """
        Recreate a node so that it picks up its current user configuration
        """
        old = self._nodes[str(uuid)]
        self._nodes[str(uuid)] = self._make_node(old.uuid, old.yaml(), self._config.node_config(uuid))
        return self._nodes[str(uuid)]

    def delete(self, uuid):
        del self._nodes[str(uuid)]

    def all(self):
        return self._nodes.values()

    def reset(self):
        self._nodes.clear()
