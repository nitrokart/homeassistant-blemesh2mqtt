from .generic import Generic

from bluetooth_mesh import models


class Switch(Generic):
    """
    Generic interface for switch nodes

    Supports the GenericOnOffServer model for turning a switch or plug on and off.
    For now only a single element is supported.
    """

    OnOffProperty = "onoff"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._features = set()

    def supports(self, property):
        return property in self._features

    async def turn_on(self, transition_time=0.5):
        await self.set_onoff(True, transition_time)

    async def turn_off(self, transition_time=0.5):
        await self.set_onoff(False, transition_time)

    async def bind(self, app):
        await super().bind(app)

        if await self.bind_model(models.GenericOnOffServer):
            self._features.add(Switch.OnOffProperty)
            await self.get_onoff()
