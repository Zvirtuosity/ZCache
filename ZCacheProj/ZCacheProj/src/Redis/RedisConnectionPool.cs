using System;
using System.Collections.Generic;
using System.Linq;
using System.Net;
using System.Text;
using System.Threading.Tasks;

namespace ZCacheProj.Redis
{
    /// <summary>
    /// Redis 实体存储数据结构协议版本号。
    /// </summary>
    public enum RedisStorageVersion
    {
        /// <summary>
        /// 初代版本：基础单 Key-Value 键值存储模式。
        /// </summary>
        Default = 0,
        /// <summary>
        /// 第二代版本：按实体类型聚合为 Redis Hash 结构存储（Field 为主键）。
        /// </summary>
        Hash = 5,
        /// <summary>
        /// 第三代版本：实体采用 Redis Hash 存储，并配合复合多键映射表加速关联检索。
        /// </summary>
        HashMutilKeyMap = 7
    }

    /// <summary>
    /// Redis 连接池管理与服务节点指纹初始化骨架类。
    /// </summary>
    public static class RedisConnectionPool
    {
        /// <summary>
        /// 初始化当前服务节点的唯一指纹与 Redis 元数据原型。
        /// </summary>
        private static void InitRedis()
        {
            RedisInfo info = null;

            info = "".ParseJson<RedisInfo>();

            string host = Dns.GetHostName();
            string serverPath = MathUtils.RuntimePath;
            string hashCode = MathUtils.ToHexMd5Hash(host + serverPath);

            info.HashCode = hashCode;
            info.ServerPath = serverPath;
            //info.ServerHost = host;
            info.StarTime = DateTime.Now;


        }
    }
}
