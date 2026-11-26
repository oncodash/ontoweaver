""" Base class for errors management.
"""
import logging

logger = logging.getLogger("ontoweaver")

class ErrorManager:
    def __init__(self, raise_errors = True, delayed_print_limit = 20):
        self.raise_errors = raise_errors
        self.delayed_errors = []
        self.delayed_warnings = []
        self.delayed_infos = []
        self.delayed_print_limit = delayed_print_limit

    def format_msg(self, msg, section = None, index = None, exception = RuntimeError, indent = 0):
        location = ""
        if section:
            location = f" [for {section}"
            if index:
                location += f" #{index}"
            location += "]"

        err = "\t"*indent
        if exception:
            err += f"{exception.__name__}: "
        err += msg
        err += location

        return err


    def error(self, msg, section = None, index = None, exception = RuntimeError, indent = 0):
        err = self.format_msg(msg, section, index, exception, indent)
        logger.error(err)

        if self.raise_errors:
            raise exception(err)

        return err

    def __call__(self, msg, section = None, index = None, exception = RuntimeError, indent = 0):
        return self.error(msg, section, index, exception, indent)


    def delay_error(self, msg, section = None, index = None, indent = 0):
        err = self.format_msg(msg, section = section, index = index, indent = indent)
        if logging.getLevelName(logger.level) == "DEBUG":
            logger.error(err)
        self.delayed_errors.append(err)

    def delay_warning(self, msg, section = None, index = None, indent = 0):
        warn = self.format_msg(msg, section = section, index = index, indent = indent, exception = None)
        if logging.getLevelName(logger.level) == "DEBUG":
            logger.warning(warn)
        self.delayed_warnings.append(warn)

    def delay_info(self, msg, section = None, indent = 0):
        info = self.format_msg(msg, section = section, indent = indent, exception = None)
        if logging.getLevelName(logger.level) == "DEBUG":
            logger.info(info)
        self.delayed_infos.append(info)


    def log_missing_key(self, key, row):
        """Helper function for logging a common problem in a standardized way."""
        available = "`, `".join(row.keys())
        self.delay_warning(f"Column `{key}` not found in data. Available columns: `{available}`")

    def log_all(self):
        msg = "There's more than " + str(self.delayed_print_limit) + " delayed {}, I will stop printing them here. Run in DEBUG mode to see them all, or increase `delayed_print_limit` to see more."

        if self.delayed_infos:
            logger.debug(f"{type(self).__name__} issued {len(self.delayed_infos)} infos:")
            delayed = set(self.delayed_infos)
            for info in delayed:
                # No print limit for infos
                logger.info(f"> {info}")

        if self.delayed_warnings:
            logger.warning(f"Delayed {len(self.delayed_warnings)} warnings from {type(self).__name__}:")
            delayed = set(self.delayed_warnings)
            for i,warn in enumerate(delayed):
                if i <= self.delayed_print_limit or logger.isEnabledFor(logging.DEBUG):
                    logger.warning(f"> {warn}")
                else:
                    logger.warning("[...]")
                    logger.warning(msg.format("warnings"))
                    break

        if self.delayed_errors:
            logger.error(f"Delayed {len(self.delayed_errors)} errors from {type(self).__name__}:")
            delayed = set(self.delayed_errors)
            for i,err in enumerate(delayed):
                if i <= self.delayed_print_limit or logger.isEnabledFor(logging.DEBUG):
                    logger.error(f"> {err}")
                else:
                    logger.warning("[...]")
                    logger.warning(msg.format("errors"))
                    break
            return True
        else:
            return False

    def __del__(self):
        self.log_all()

default = ErrorManager()

def deprecate_raise_errors(**kwargs):
    if "error_manager" in kwargs:

        assert not("error_manager" in kwargs and "raise_errors" in kwargs), \
            "You cannot pass both `raise_errors` AND `error_manager`. Use only `error_manager`."

        assert not("error_manager" in kwargs and "delayed_print_limit" in kwargs), \
            "You cannot pass both `delayed_print_limit` AND `error_manager`. Use only `error_manager`."

        return kwargs["error_manager"]

    raise_errors = True
    delayed_print_limit = 20

    if "raise_errors" in kwargs:
        logger.warning(f"`raise_errors` is deprecated, you should only pass `error_manager`.")
        raise_errors = kwargs["raise_errors"]

    if "delayed_print_limit" in kwargs:
        logger.warning(f"`delayed_print_limit` is deprecated, you should only pass `error_manager`.")
        delayed_print_limit = kwargs["delayed_print_limit"]

    return ErrorManager(raise_errors, delayed_print_limit)

