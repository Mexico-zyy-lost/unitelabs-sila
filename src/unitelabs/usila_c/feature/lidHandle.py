import asyncio
import logging

from unitelabs.cdk import sila

from unitelabs.usila_c.feature.baseCtrl import (
    CommandResult,
    DeviceCommandError,
    Position3D,
)
from unitelabs.usila_c.socket_client import UdsClient

logger = logging.getLogger(__name__)


# -----------------------------------------------------------------------------
# LiquidHandling Feature，UDS外部注入，和DeviceBaseFeature架构对齐
# 提供分液功能
# -----------------------------------------------------------------------------
class LIDFeature(sila.Feature):
    def __init__(self, uds: UdsClient):
        super().__init__(
            identifier="LID",
            name="LID",
            category="application",
            version="1.0",
            description="提供分液功能",
        )
        logger.info("🟢 LIDFeature initialized, UDS injected")
        self.uds: UdsClient = uds
        self._connected: bool = False

    async def _get_uds(self) -> UdsClient:
        """获取UDS客户端，做连接状态校验，与DeviceBaseFeature保持一致"""
        if self.uds is None:
            raise sila.DeviceError("UDS客户端实例为空，设备未初始化")
        await self._ensure_conn()
        return self.uds

    async def _ensure_conn(self):
        """懒连接，第一次命令调用才建立UDS连接"""
        if not self._connected:
            logger.info("LIDFeature: 正在建立UDS连接 ...")
            await self.uds.connect()
            self._connected = True
            logger.info("✅ LIDFeature UDS连接完成")

    # ------------------------------
    # Commands
    # ------------------------------
    @sila.ObservableCommand(name="AttachTip", errors=[DeviceCommandError])
    async def AttachTip(
        self,
        *,
        tip_position: Position3D,
        press_force: float,
        timeout: int = 10,
        status: sila.Status,
        intermediate: sila.Intermediate[str],
    ) -> CommandResult:
        """
        安装Tip头。Server自动选择移液Z轴。

        .. parameter:: tip_position: Tip位置（逻辑坐标，单位 mm）
        .. parameter:: press_force: 压装力（单位 N）

        Errors:
            DeviceCommandError: 设备底层命令执行失败
        """
        try:
            intermediate.send("开始安装Tip头")

            uds = await self._get_uds()

            req_params = {
                "tip_position": {"x": tip_position.x, "y": tip_position.y, "z": tip_position.z},
                "press_speed": press_force,
            }

            intermediate.send("下发安装指令至下位机")

            resp = await uds.send_request(cmd="move_multi5", params=req_params, timeout=timeout)
            ret_code = resp.get("code", -1)

            if ret_code != 0:
                err_msg = resp.get("msg", "AttachTip command failed")
                raise DeviceCommandError(f"AttachTip fail, code={ret_code}, msg={err_msg}")

            intermediate.send("Tip头安装完成")

            return CommandResult.from_dict(
                success=True,
                message="Tip头安装完成",
                data={
                    "tip_position_x": str(tip_position.x),
                    "tip_position_y": str(tip_position.y),
                    "tip_position_z": str(tip_position.z),
                    "press_force": str(press_force),
                },
            )

        except asyncio.CancelledError:
            raise
        except DeviceCommandError as e:
            intermediate.send(f"Tip头安装失败:{e!s}")
            return CommandResult.from_dict(False, str(e), {})
        except Exception as e:
            logger.exception("AttachTip exception")
            err_msg = f"通信异常:{e!s}"
            intermediate.send(err_msg)
            return CommandResult.from_dict(False, err_msg, {})

    @sila.ObservableCommand(name="Aspirate", errors=[DeviceCommandError])
    async def Aspirate(
        self,
        *,
        target_position: Position3D,
        volume: float,
        aspirate_speed: float,
        immersion_depth: float,
        timeout: int = 10,
        status: sila.Status,
        intermediate: sila.Intermediate[str],
    ) -> CommandResult:
        """
        吸液。

        .. parameter:: target_position: 吸液位置（逻辑坐标，单位 mm）
        .. parameter:: volume: 吸液体积（单位 μL）
        .. parameter:: aspirate_speed: 吸液速度（单位 μL/s）
        .. parameter:: immersion_depth: 浸入深度（单位 mm）

        Errors:
            DeviceCommandError: 设备底层命令执行失败
        """
        try:
            intermediate.send("开始吸液")

            uds = await self._get_uds()

            req_params = {
                "target_position": {"x": target_position.x, "y": target_position.y, "z": target_position.z},
                "vol": volume,
                "spd": aspirate_speed,
                "id": immersion_depth,
            }

            intermediate.send("针头下降中...")
            intermediate.send("下发吸液指令至下位机")

            # 拿到CommandExecution对象
            cmd_exec = status.command_execution

            # 单次命令的CommandExecutionUUID（uuid.UUID对象）
            exec_uuid = cmd_exec.command_execution_uuid

            # 转为字符串，用于UDS、日志、下位机通信
            exec_uuid_str = str(exec_uuid)

            intermediate.send(f"当前命令ExecutionUUID: {exec_uuid_str}")

            resp = await uds.send_request(cmd="move_multi6", params=req_params, uuid=exec_uuid_str, timeout=timeout)
            ret_code = resp.get("code", -1)

            if ret_code != 0:
                err_msg = resp.get("msg", "Aspirate command failed")
                raise DeviceCommandError(f"Aspirate fail, code={ret_code}, msg={err_msg}")

            intermediate.send("吸液完成")

            return CommandResult.from_dict(
                success=True,
                message="吸液完成",
                data={
                    "target_position_x": str(target_position.x),
                    "target_position_y": str(target_position.y),
                    "target_position_z": str(target_position.z),
                    "volume": str(volume),
                    "aspirate_speed": str(aspirate_speed),
                },
            )

        except asyncio.CancelledError:
            raise
        except DeviceCommandError as e:
            intermediate.send(f"吸液失败:{e!s}")
            return CommandResult.from_dict(False, str(e), {})
        except Exception as e:
            logger.exception("Aspirate exception")
            err_msg = f"通信异常:{e!s}"
            intermediate.send(err_msg)
            return CommandResult.from_dict(False, err_msg, {})

    @sila.ObservableCommand(name="Dispense", errors=[DeviceCommandError])
    async def Dispense(
        self,
        *,
        target_position: Position3D,
        volume: float,
        dispense_speed: float,
        RecoveryVolume: float,
        timeout: int = 10,
        status: sila.Status,
        intermediate: sila.Intermediate[str],
    ) -> CommandResult:
        """
        排液。

        .. parameter:: target_position: 排液位置（逻辑坐标，单位 mm）
        .. parameter:: volume: 排液体积（单位 μL）
        .. parameter:: dispense_speed: 排液速度（单位 μL/s）
        .. parameter:: RecoveryVolume: 浸入深度（单位 mm）

        Errors:
            DeviceCommandError: 设备底层命令执行失败
        """
        try:
            intermediate.send("开始排液")

            uds = await self._get_uds()

            req_params = {
                "tip_position": {"x": target_position.x, "y": target_position.y, "z": target_position.z},
                "vol": volume,
                "bVol": RecoveryVolume,
                "spd": dispense_speed,
            }

            intermediate.send("针头下降中...")
            intermediate.send("下发排液指令至下位机")

            # 拿到CommandExecution对象
            cmd_exec = status.command_execution

            # 单次命令的CommandExecutionUUID（uuid.UUID对象）
            exec_uuid = cmd_exec.command_execution_uuid

            # 转为字符串，用于UDS、日志、下位机通信
            exec_uuid_str = str(exec_uuid)

            intermediate.send(f"当前命令ExecutionUUID: {exec_uuid_str}")

            resp = await uds.send_request(cmd="move_multi7", params=req_params, uuid=exec_uuid_str, timeout=timeout)
            ret_code = resp.get("code", -1)

            if ret_code != 0:
                err_msg = resp.get("msg", "Dispense command failed")
                raise DeviceCommandError(f"Dispense fail, code={ret_code}, msg={err_msg}")

            intermediate.send("排液完成")

            return CommandResult.from_dict(
                success=True,
                message="排液完成",
                data={
                    "target_position_x": str(target_position.x),
                    "target_position_y": str(target_position.y),
                    "target_position_z": str(target_position.z),
                    "volume": str(volume),
                    "dispense_speed": str(dispense_speed),
                },
            )

        except asyncio.CancelledError:
            raise
        except DeviceCommandError as e:
            intermediate.send(f"排液失败:{e!s}")
            return CommandResult.from_dict(False, str(e), {})
        except Exception as e:
            logger.exception("Dispense exception")
            err_msg = f"通信异常:{e!s}"
            intermediate.send(err_msg)
            return CommandResult.from_dict(False, err_msg, {})

    @sila.ObservableCommand(name="EjectTip", errors=[DeviceCommandError])
    async def EjectTip(
        self,
        *,
        eject_position: Position3D,
        eject_force: float,
        timeout: int = 10,
        status: sila.Status,
        intermediate: sila.Intermediate[str],
    ) -> CommandResult:
        """
        退Tip头。

        .. parameter:: eject_position: 退Tip位置（逻辑坐标，单位 mm）
        .. parameter:: eject_force: 退Tip力（单位 N）

        Errors:
            DeviceCommandError: 设备底层命令执行失败
        """
        try:
            intermediate.send("开始退Tip头")

            uds = await self._get_uds()

            req_params = {
                "tip_position": {"x": eject_position.x, "y": eject_position.y, "z": eject_position.z},
                "pow": eject_force,
            }

            intermediate.send("下发退Tip指令至下位机")

            # 拿到CommandExecution对象
            cmd_exec = status.command_execution

            # 单次命令的CommandExecutionUUID（uuid.UUID对象）
            exec_uuid = cmd_exec.command_execution_uuid

            # 转为字符串，用于UDS、日志、下位机通信
            exec_uuid_str = str(exec_uuid)

            intermediate.send(f"当前命令ExecutionUUID: {exec_uuid_str}")

            resp = await uds.send_request(cmd="move_multi8", params=req_params, uuid=exec_uuid_str, timeout=timeout)
            ret_code = resp.get("code", -1)

            if ret_code != 0:
                err_msg = resp.get("msg", "EjectTip command failed")
                raise DeviceCommandError(f"EjectTip fail, code={ret_code}, msg={err_msg}")

            intermediate.send("Tip头退出完成")

            return CommandResult.from_dict(
                success=True,
                message="Tip头退出完成",
                data={
                    "eject_position_x": str(eject_position.x),
                    "eject_position_y": str(eject_position.y),
                    "eject_position_z": str(eject_position.z),
                    "eject_force": str(eject_force),
                },
            )

        except asyncio.CancelledError:
            raise
        except DeviceCommandError as e:
            intermediate.send(f"Tip头退出失败:{e!s}")
            return CommandResult.from_dict(False, str(e), {})
        except Exception as e:
            logger.exception("EjectTip exception")
            err_msg = f"通信异常:{e!s}"
            intermediate.send(err_msg)
            return CommandResult.from_dict(False, err_msg, {})

    @sila.ObservableCommand(name="DetectLiquidLevel", errors=[DeviceCommandError])
    async def DetectLiquidLevel(
        self,
        *,
        SafePosition: Position3D,
        ProbeSpeed: float,
        MaxProbeDepth: float,
        timeout: int = 10,
        status: sila.Status,
        intermediate: sila.Intermediate[str],
    ) -> CommandResult:
        """
        检测液位。

        .. parameter:: SafePosition: 安全位置（逻辑坐标，单位 mm）
        .. parameter:: ProbeSpeed: 探针速度（单位 mm/s）
        .. parameter:: MaxProbeDepth: 最大探针深度（单位 mm）

        Errors:
            DeviceCommandError: 设备底层命令执行失败
        """
        try:
            intermediate.send("开始检测液位")

            uds = await self._get_uds()

            req_params = {
                "target_position": {"x": SafePosition.x, "y": SafePosition.y, "z": SafePosition.z},
                "probe_speed": ProbeSpeed,
                "max_probe_depth": MaxProbeDepth,
            }

            intermediate.send("下发检测液位指令至下位机")

            # 拿到CommandExecution对象
            cmd_exec = status.command_execution

            # 单次命令的CommandExecutionUUID（uuid.UUID对象）
            exec_uuid = cmd_exec.command_execution_uuid

            # 转为字符串，用于UDS、日志、下位机通信
            exec_uuid_str = str(exec_uuid)

            intermediate.send(f"当前命令ExecutionUUID: {exec_uuid_str}")

            resp = await uds.send_request(cmd="move_multi9", params=req_params, uuid=exec_uuid_str, timeout=timeout)
            ret_code = resp.get("code", -1)
            pos = resp.get("position", {})

            if ret_code != 0:
                err_msg = resp.get("msg", "DetectLiquidLevel command failed")
                raise DeviceCommandError(f"DetectLiquidLevel fail, code={ret_code}, msg={err_msg}")

            intermediate.send("液位检测完成")

            return CommandResult.from_dict(
                success=True,
                message="液位检测完成",
                data={
                    "safe_position_x": str(SafePosition.x),
                    "safe_position_y": str(SafePosition.y),
                    "safe_position_z": str(pos),
                    "probe_speed": str(ProbeSpeed),
                    "max_probe_depth": str(MaxProbeDepth),
                },
            )

        except asyncio.CancelledError:
            raise
        except DeviceCommandError as e:
            intermediate.send(f"液位检测失败:{e!s}")
            return CommandResult.from_dict(False, str(e), {})
        except Exception as e:
            logger.exception("DetectLiquidLevel exception")
            err_msg = f"通信异常:{e!s}"
            intermediate.send(err_msg)
            return CommandResult.from_dict(False, err_msg, {})

    @sila.ObservableCommand(name="AspirateAtLevel", errors=[DeviceCommandError])
    async def AspirateAtLevel(
        self,
        *,
        TargetPosition: Position3D,
        Volume: float,
        AspirateSpeed: float,
        ImmersionDepth: float,
        timeout: int = 10,
        status: sila.Status,
        intermediate: sila.Intermediate[str],
    ) -> CommandResult:
        """
        按液面高度吸液。

        .. parameter:: TargetPosition: 退Tip位置（逻辑坐标，单位 mm）
        .. parameter:: Volume: 吸液量（单位 μL）
        .. parameter:: AspirateSpeed: 吸液速度（单位 mm/s）
        .. parameter:: ImmersionDepth: 浸入深度（单位 mm）

        Errors:
            DeviceCommandError: 设备底层命令执行失败
        """
        try:
            intermediate.send("开始退Tip头")

            uds = await self._get_uds()

            req_params = {
                "tip_position": {"x": TargetPosition.x, "y": TargetPosition.y, "z": TargetPosition.z},
                "volume": Volume,
                "aspirate_speed": AspirateSpeed,
                "immersion_depth": ImmersionDepth,
            }

            intermediate.send("下发退Tip指令至下位机")

            # 拿到CommandExecution对象
            cmd_exec = status.command_execution

            # 单次命令的CommandExecutionUUID（uuid.UUID对象）
            exec_uuid = cmd_exec.command_execution_uuid

            # 转为字符串，用于UDS、日志、下位机通信
            exec_uuid_str = str(exec_uuid)

            intermediate.send(f"当前命令ExecutionUUID: {exec_uuid_str}")

            resp = await uds.send_request(cmd="move_multi10", params=req_params, uuid=exec_uuid_str, timeout=timeout)
            ret_code = resp.get("code", -1)

            if ret_code != 0:
                err_msg = resp.get("msg", "AspirateAtLevel command failed")
                raise DeviceCommandError(f"AspirateAtLevel fail, code={ret_code}, msg={err_msg}")

            intermediate.send("Tip头退出完成")

            return CommandResult.from_dict(
                success=True,
                message="Tip头退出完成",
                data={
                    "target_position_x": str(TargetPosition.x),
                    "target_position_y": str(TargetPosition.y),
                    "target_position_z": str(TargetPosition.z),
                    "volume": str(Volume),
                    "aspirate_speed": str(AspirateSpeed),
                    "immersion_depth": str(ImmersionDepth),
                },
            )

        except asyncio.CancelledError:
            raise
        except DeviceCommandError as e:
            intermediate.send(f"Tip头退出失败:{e!s}")
            return CommandResult.from_dict(False, str(e), {})
        except Exception as e:
            logger.exception("EjectTip exception")
            err_msg = f"通信异常:{e!s}"
            intermediate.send(err_msg)
            return CommandResult.from_dict(False, err_msg, {})
