from typing import Callable, Dict, List, Any
import logging

logger = logging.getLogger("cliper.event_bus")


class EventBus:
    """
    Central EventBus for publish-subscribe event-driven messaging across components.
    Loosely couples UI components, services, and background workers.
    """

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(EventBus, cls).__new__(cls)
            cls._instance._subscribers: Dict[str, List[Callable[[Any], None]]] = {}
        return cls._instance

    def subscribe(self, topic: str, callback: Callable[[Any], None]):
        """Subscribes a callback function to a specified topic."""
        if topic not in self._subscribers:
            self._subscribers[topic] = []
        if callback not in self._subscribers[topic]:
            self._subscribers[topic].append(callback)
            logger.debug(f"Subscribed callback {callback.__name__ if hasattr(callback, '__name__') else callback} to topic '{topic}'")

    def unsubscribe(self, topic: str, callback: Callable[[Any], None]):
        """Unsubscribes a callback function from a topic."""
        if topic in self._subscribers and callback in self._subscribers[topic]:
            self._subscribers[topic].remove(callback)

    def publish(self, topic: str, data: Any = None):
        """Publishes event data to all subscribers of a specified topic."""
        if topic in self._subscribers:
            for callback in list(self._subscribers[topic]):
                try:
                    callback(data)
                except Exception as e:
                    logger.error(f"Error executing callback for topic '{topic}': {e}")


# Singleton instance
event_bus = EventBus()
