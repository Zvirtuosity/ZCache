using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Threading.Tasks;

namespace ZCacheProj.Redis
{
    /// <summary>
    /// Redis 客户端与服务节点自注册元数据模型。
    /// </summary>
    public class RedisInfo
    {
        /// <summary>
        /// 初始化节点元数据实例，默认启用 <see cref="RedisStorageVersion.Hash"/> 存储版本。
        /// </summary>
        public RedisInfo()
        {
            ClientVersion = RedisStorageVersion.Hash;
            //SlaveSet = new Dictionary<string, RedisInfo>();
        }
        /// <summary>
        /// 服务节点唯一指纹哈希（通常由 HostName + RuntimePath 计算 MD5 生成）。
        /// </summary>
        public string HashCode { get; set; }

        /// <summary>
        /// 当前节点使用的 Redis 实体存储协议版本。
        /// </summary>
        public RedisStorageVersion ClientVersion { get; set; }

        /// <summary>
        /// 服务宿主机器名或绑定主机地址。
        /// </summary>
        public string ServerHost { get; set; }

        /// <summary>
        /// 当前服务进程本地运行目录路径。
        /// </summary>
        public string ServerPath { get; set; }
        /// <summary>
        /// 实体序列化器格式标识（支持 "Json" 或 "Protobuf"，规划默认向 "Protobuf" 演进）。
        /// </summary>
        public string SerializerType { get; set; }

        /// <summary>
        /// 服务节点启动并初始化缓存连接的时间戳。
        /// </summary>
        public DateTime StarTime { get; set; }
        /// <summary>
        /// 从节点拓扑映射表（预留主从架构扩展）。
        /// </summary>
        //public Dictionary<string, RedisInfo> SlaveSet { get; set; }
    }
}
